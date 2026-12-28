#!/usr/bin/env python3
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import ks_2samp, wasserstein_distance
from sklearn.dummy import DummyClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import confusion_matrix, matthews_corrcoef, roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.features import FEATURES_5_CORE
from src.metrics import compute_classification_metrics
from src.models import fit_unified_model, predict_unified
from src.psri import compute_mmd_rbf, compute_psri_data_profile

PARQUET_DIR = ROOT / "data" / "mapped" / "v11_real_tools"
OUT_STUDY = ROOT / "results" / "v11" / "v11_real_tools_study_results.json"
OUT_REVERSALS = ROOT / "results" / "v11" / "v11_reversal_diagnosis.json"

ALL_TOOLS = [
    "zeek_7_0_5_ip",
    "zeek_7_0_5_payload",
    "nfstream_6_6_0_frame",
    "nfstream_6_6_0_ip",
    "cicflowmeter_0_5_0",
]
MODELS = ["random_forest", "xgboost", "logistic_regression"]
SEEDS = [42, 7, 13, 99, 2024]
MAX_TRAIN, MAX_VAL, MAX_TEST = 8000, 2000, 15000


def _sig_set(df: pd.DataFrame) -> set:
    arr = df[FEATURES_5_CORE].to_numpy(dtype=np.float64)
    return set(map(tuple, arr))


def _dedup_globally_before_split(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    n_raw = len(df)
    g = df.groupby(FEATURES_5_CORE, sort=False)["label"].nunique()
    conflict_keys = g[g > 1].index
    n_conflicts = int(len(conflict_keys))
    if n_conflicts > 0:
        conflict_set = set(conflict_keys) if isinstance(conflict_keys[0], tuple) else {(k,) for k in conflict_keys}
        keep_mask = [tuple(row) not in conflict_set for row in df[FEATURES_5_CORE].to_numpy(dtype=np.float64)]
        df_clean = df.loc[keep_mask].copy()
    else:
        df_clean = df.copy()
    n_after_conflict = len(df_clean)
    df_dedup = df_clean.drop_duplicates(subset=FEATURES_5_CORE, keep="first").reset_index(drop=True)
    stats = {
        "n_raw": int(n_raw),
        "n_conflicting_5core_tuples_dropped": n_conflicts,
        "n_rows_dropped_as_conflicts": int(n_raw - n_after_conflict),
        "n_exact_dup_rows_dropped": int(n_after_conflict - len(df_dedup)),
        "n_after_dedup": int(len(df_dedup)),
        "dedup_removed_pct": round(float((1.0 - len(df_dedup) / max(n_raw, 1)) * 100.0), 2),
    }
    return df_dedup, stats


def _cap_stratified(df: pd.DataFrame, max_n: int, seed: int) -> pd.DataFrame:
    if len(df) <= max_n:
        return df.reset_index(drop=True)
    y = df["label"].to_numpy(dtype=int)
    if len(np.unique(y)) < 2 or np.bincount(y, minlength=2).min() < 2:
        return df.sample(n=max_n, random_state=seed).reset_index(drop=True)
    idx, _ = train_test_split(np.arange(len(df)), train_size=max_n, stratify=y, random_state=seed)
    return df.iloc[idx].reset_index(drop=True)


def build_splits_strict(df: pd.DataFrame, dedup: bool, seed: int = 42):
    dstats = {}
    if dedup:
        work, dstats = _dedup_globally_before_split(df)
    else:
        work = df.reset_index(drop=True)
        dstats = {"n_raw": int(len(df)), "n_after_dedup": int(len(df)), "dedup_removed_pct": 0.0}

    y = work["label"].to_numpy(dtype=int)
    counts = np.bincount(y, minlength=2)
    if len(work) < 40 or counts.min() < 10:
        return None, dstats

    idx = np.arange(len(work))
    i_tr, i_tmp = train_test_split(idx, test_size=0.40, stratify=y, random_state=seed)
    i_va, i_te = train_test_split(i_tmp, test_size=0.625, stratify=y[i_tmp], random_state=seed)
    tr = _cap_stratified(work.iloc[i_tr], MAX_TRAIN, seed)
    va = _cap_stratified(work.iloc[i_va], MAX_VAL, seed + 1)
    te = _cap_stratified(work.iloc[i_te], MAX_TEST, seed + 2)

    s_tr, s_va, s_te = _sig_set(tr), _sig_set(va), _sig_set(te)
    ov_tr_te = len(s_tr & s_te)
    ov_tr_va = len(s_tr & s_va)
    ov_va_te = len(s_va & s_te)
    dstats["cross_split_5core_overlap"] = {
        "train_val_unique_shared": int(ov_tr_va),
        "train_test_unique_shared": int(ov_tr_te),
        "val_test_unique_shared": int(ov_va_te),
        "test_rows_seen_in_train_pct": round(
            float(np.mean([tuple(r) in s_tr for r in te[FEATURES_5_CORE].to_numpy(dtype=np.float64)]) * 100.0), 2
        ),
    }
    if dedup:
        assert ov_tr_te == 0 and ov_tr_va == 0 and ov_va_te == 0, "LEAKAGE: duplicate 5-core crossed split!"

    vc_tr = tr["label"].value_counts().to_dict()
    vc_te = te["label"].value_counts().to_dict()
    dstats["split_sizes"] = {
        "train": int(len(tr)), "train_0": int(vc_tr.get(0, 0)), "train_1": int(vc_tr.get(1, 0)),
        "val": int(len(va)),
        "test": int(len(te)), "test_0": int(vc_te.get(0, 0)), "test_1": int(vc_te.get(1, 0)),
    }
    return (tr, va, te), dstats


def _fit_predict(model: str, Xtr, ytr, Xva, yva, Xte, seed: int, return_model: bool = False):
    if model == "logistic_regression":
        sc = StandardScaler()
        Xs = sc.fit_transform(Xtr)
        Xt = sc.transform(Xte)
        clf = LogisticRegression(max_iter=500, class_weight="balanced", random_state=seed).fit(Xs, ytr)
        pr = clf.predict_proba(Xt)[:, 1]
        out = ((pr >= 0.5).astype(int), pr, pr)
        return (*out, (clf, sc)) if return_model else out
    if model == "dummy_majority":
        clf = DummyClassifier(strategy="most_frequent").fit(Xtr, ytr)
        probs = clf.predict_proba(Xte)
        pr = probs[:, 1] if probs.shape[1] > 1 else np.zeros(len(Xte))
        out = (clf.predict(Xte), pr, pr)
        return (*out, clf) if return_model else out
    if model == "single_feat_bytes":
        j = FEATURES_5_CORE.index("flow_bytes")
        auc_s = roc_auc_score(ytr, Xtr[:, j]) if len(np.unique(ytr)) > 1 else 0.5
        sign = 1.0 if auc_s >= 0.5 else -1.0
        th = float(np.median(Xtr[:, j]))
        scores = sign * (Xte[:, j] - th)
        preds = (scores >= 0.0).astype(int)
        probs = 1.0 / (1.0 + np.exp(-np.clip(scores / (np.std(Xtr[:, j]) + 1e-6), -20, 20)))
        out = (preds, probs, scores)
        return (*out, {"sign": sign, "threshold": th}) if return_model else out
    clf, _ = fit_unified_model(model, Xtr, ytr, Xva, yva, seed=seed)
    out = predict_unified(clf, model, Xte)
    return (*out, clf) if return_model else out


def _eval_cell(tr, va, te, model: str, shuffle_labels: bool = False):
    Xtr = tr[FEATURES_5_CORE].to_numpy(dtype=np.float64)
    ytr = tr["label"].to_numpy(dtype=int)
    Xva = va[FEATURES_5_CORE].to_numpy(dtype=np.float64)
    yva = va["label"].to_numpy(dtype=int)
    Xte = te[FEATURES_5_CORE].to_numpy(dtype=np.float64)
    yte = te["label"].to_numpy(dtype=int)
    slist = [SEEDS[0]] if model in ("dummy_majority", "single_feat_bytes") else SEEDS
    mccs, rocs, fprs, f1s = [], [], [], []
    last_yp, last_ypr = None, None
    for s in slist:
        ys = np.random.default_rng(s).permutation(ytr) if shuffle_labels else ytr
        yp, ypr, raw = _fit_predict(model, Xtr, ys, Xva, yva, Xte, seed=s)
        m = compute_classification_metrics(yte, yp, ypr, raw_score=raw)
        mccs.append(m["mcc"])
        if m["roc_auc"] is not None:
            rocs.append(m["roc_auc"])
        fprs.append(m["fpr"])
        f1s.append(m["f1"])
        if s == slist[0]:
            last_yp, last_ypr = yp, ypr
    return {
        "mcc": round(float(np.mean(mccs)), 4),
        "mcc_std": round(float(np.std(mccs)), 4),
        "roc_auc": round(float(np.mean(rocs)), 4) if rocs else None,
        "fpr": round(float(np.mean(fprs)), 4),
        "f1": round(float(np.mean(f1s)), 4),
    }, (last_yp, last_ypr, yte)


def _boot_ci(vals: list[float], n_boot: int = 2000, seed: int = 42):
    arr = np.asarray(vals, dtype=np.float64)
    if len(arr) < 2:
        v = round(float(arr[0]), 4) if len(arr) else None
        return [v, v]
    rng = np.random.default_rng(seed)
    bs = [float(np.mean(rng.choice(arr, size=len(arr), replace=True))) for _ in range(n_boot)]
    return [round(float(np.percentile(bs, 2.5)), 4), round(float(np.percentile(bs, 97.5)), 4)]


def _low_prevalence_stats(y_true, y_pred, prevalences=(0.001, 0.01, 0.05, 0.10), n_draws=20, seed=42):
    rng = np.random.default_rng(seed)
    pos = np.where(y_true == 1)[0]
    neg = np.where(y_true == 0)[0]
    if len(pos) < 5 or len(neg) < 50:
        return {}
    out = {}
    N = 10000
    for pi in prevalences:
        np_ = max(1, int(round(N * pi)))
        nn_ = N - np_
        precs, fprs, fp10k = [], [], []
        for _ in range(n_draws):
            ip = rng.choice(pos, size=np_, replace=True)
            ineg = rng.choice(neg, size=nn_, replace=True)
            yt = np.concatenate([np.ones(np_, dtype=int), np.zeros(nn_, dtype=int)])
            yp = np.concatenate([y_pred[ip], y_pred[ineg]])
            tp = int(np.sum((yt == 1) & (yp == 1)))
            fp = int(np.sum((yt == 0) & (yp == 1)))
            precs.append(tp / (tp + fp) if (tp + fp) > 0 else 0.0)
            fprs.append(fp / max(nn_, 1))
            fp10k.append(fp)
        out[f"{pi:.3f}"] = {
            "precision_mean": round(float(np.mean(precs)), 4),
            "fpr_mean": round(float(np.mean(fprs)), 4),
            "false_alerts_per_10k": round(float(np.mean(fp10k)), 1),
        }
    return out


def _unlabeled_shift_scores(Xtr: np.ndarray, Xte: np.ndarray, seed: int = 42) -> dict:
    sc = StandardScaler()
    Xs = np.clip(sc.fit_transform(Xtr), -10, 10)
    Xt = np.clip(sc.transform(Xte), -10, 10)
    mmd = float(compute_mmd_rbf(Xs, Xt, max_n=1200, seed=seed))
    rng = np.random.default_rng(seed)
    idx_s = rng.choice(len(Xtr), size=min(len(Xtr), 2000), replace=False)
    idx_t = rng.choice(len(Xte), size=min(len(Xte), 2000), replace=False)
    ks_vals = [float(ks_2samp(Xtr[idx_s, j], Xte[idx_t, j]).statistic) for j in range(Xtr.shape[1])]
    w1_vals = []
    for j in range(Xtr.shape[1]):
        ref = np.sort(Xtr[idx_s, j])
        rs = np.searchsorted(ref, Xtr[idx_s, j], side="right") / len(ref)
        rt = np.searchsorted(ref, Xte[idx_t, j], side="right") / len(ref)
        w1_vals.append(float(wasserstein_distance(rs, rt)))
    psri = compute_psri_data_profile(
        pd.DataFrame(Xtr[idx_s], columns=FEATURES_5_CORE),
        pd.DataFrame(Xte[idx_t], columns=FEATURES_5_CORE),
        feature_cols=FEATURES_5_CORE,
        seed=seed,
    )
    return {
        "mmd": round(mmd, 5),
        "ks_mean": round(float(np.mean(ks_vals)), 5),
        "rank_w1_mean": round(float(np.mean(w1_vals)), 5),
        "psri_pf": round(float(psri["r_data_nor_pf"]), 5),
    }


def _safe_auc(y, s):
    if len(np.unique(y)) < 2 or np.std(s) == 0:
        return None
    return round(float(roc_auc_score(y, s)), 4)


def diagnose_transfer(tr: pd.DataFrame, va: pd.DataFrame, te: pd.DataFrame, tag: str) -> dict:
    Xtr = tr[FEATURES_5_CORE].to_numpy(dtype=np.float64)
    ytr = tr["label"].to_numpy(dtype=int)
    Xva = va[FEATURES_5_CORE].to_numpy(dtype=np.float64)
    yva = va["label"].to_numpy(dtype=int)
    Xte = te[FEATURES_5_CORE].to_numpy(dtype=np.float64)
    yte = te["label"].to_numpy(dtype=int)

    feat_stats = {}
    sign_flips = []
    for j, fn in enumerate(FEATURES_5_CORE):
        def _st(X, y):
            out = {}
            for cls, name in ((0, "benign"), (1, "attack")):
                v = X[y == cls, j]
                out[name] = {
                    "median": float(np.median(v)),
                    "q25": float(np.percentile(v, 25)),
                    "q75": float(np.percentile(v, 75)),
                    "mean": float(np.mean(v)),
                    "std": float(np.std(v)),
                }
            out["single_feat_auc"] = _safe_auc(y, X[:, j])
            return out

        s_st = _st(Xtr, ytr)
        t_st = _st(Xte, yte)
        s_std = float(np.std(Xtr[:, j])) + 1e-12
        z_shift = float((np.mean(Xte[:, j]) - np.mean(Xtr[:, j])) / s_std)
        sa, ta = s_st["single_feat_auc"], t_st["single_feat_auc"]
        flipped = bool(sa is not None and ta is not None and ((sa - 0.5) * (ta - 0.5) < -0.09))
        if flipped:
            sign_flips.append(fn)
        feat_stats[fn] = {
            "source": s_st,
            "target": t_st,
            "target_mean_z_shift_vs_src": round(z_shift, 4),
            "direction_flipped": flipped,
        }

    model_diags = {}
    for m in ("random_forest", "logistic_regression", "xgboost"):
        yp, ypr, raw, clf_obj = _fit_predict(m, Xtr, ytr, Xva, yva, Xte, seed=42, return_model=True)
        tn, fp, fn_c, tp = confusion_matrix(yte, yp, labels=[0, 1]).ravel()
        d = {
            "mcc": round(float(matthews_corrcoef(yte, yp)), 4),
            "roc_auc": _safe_auc(yte, ypr),
            "pred_pos_rate": round(float(np.mean(yp)), 4),
            "actual_prevalence": round(float(np.mean(yte)), 4),
            "fpr": round(float(fp / max(fp + tn, 1)), 4),
            "tpr": round(float(tp / max(tp + fn_c, 1)), 4),
            "confusion_matrix": {"tn": int(tn), "fp": int(fp), "fn": int(fn_c), "tp": int(tp)},
            "prob_benign_median": round(float(np.median(ypr[yte == 0])), 4) if np.any(yte == 0) else None,
            "prob_attack_median": round(float(np.median(ypr[yte == 1])), 4) if np.any(yte == 1) else None,
        }
        if m == "logistic_regression":
            lr_clf, _ = clf_obj
            d["standardized_weights"] = {FEATURES_5_CORE[j]: round(float(lr_clf.coef_[0, j]), 4) for j in range(5)}
            d["intercept"] = round(float(lr_clf.intercept_[0]), 4)
        elif m == "random_forest" and hasattr(clf_obj, "feature_importances_"):
            d["feature_importances"] = {FEATURES_5_CORE[j]: round(float(clf_obj.feature_importances_[j]), 4) for j in range(5)}
        model_diags[m] = d

    return {
        "pair": tag,
        "flipped_features": sign_flips,
        "features": feat_stats,
        "models_seed42": model_diags,
    }


def build_disjoint_target_partitions(lab: str, df_raw: pd.DataFrame, dedup: bool) -> list[dict]:
    parts = []
    if lab == "lab1_ctu_iot23":
        pairs = [
            ("cap1_to_cap3", "CTU-IoT-Malware-Capture-1-1", "CTU-IoT-Malware-Capture-3-1", "capture_disjoint"),
            ("cap3_to_cap1", "CTU-IoT-Malware-Capture-3-1", "CTU-IoT-Malware-Capture-1-1", "capture_disjoint"),
        ]
        for pid, c_lbl, c_ev, kind in pairs:
            dl = df_raw[df_raw["capture_id"] == c_lbl].copy()
            de = df_raw[df_raw["capture_id"] == c_ev].copy()
            parts.append((pid, kind, dl, de))
    elif lab == "lab2_farmflow":
        pairs = [
            ("08_to_09", "08_2022", "09_2022", "capture_month_disjoint"),
            ("09_to_08", "09_2022", "08_2022", "capture_month_disjoint"),
        ]
        for pid, m_lbl, m_ev, kind in pairs:
            dl = df_raw[df_raw["capture_id"].str.startswith(m_lbl)].copy()
            de = df_raw[df_raw["capture_id"].str.startswith(m_ev)].copy()
            parts.append((pid, kind, dl, de))
    elif lab == "lab3_dapt2020_asu":
        d2 = df_raw[df_raw["capture_id"] == "day2_edge_recon"].copy()
        atk_ts = d2.loc[d2["label"] == 1, "ts_start"].to_numpy(dtype=np.float64)
        if len(atk_ts) >= 20:
            t_cut = float(np.median(atk_ts))
            early = d2[d2["ts_start"] < t_cut].copy()
            late = d2[d2["ts_start"] > t_cut].copy()
            parts.append(("early_to_late", "chronological_time_disjoint", early, late))
            parts.append(("late_to_early", "chronological_time_disjoint", late, early))
    elif lab == "lab3_kitsune_bgu":
        atk_ts = df_raw.loc[df_raw["label"] == 1, "ts_start"].to_numpy(dtype=np.float64)
        if len(atk_ts) >= 20:
            t_cut = float(np.median(atk_ts))
            early = df_raw[df_raw["ts_start"] < t_cut].copy()
            late = df_raw[df_raw["ts_start"] > t_cut].copy()
            parts.append(("early_to_late", "chronological_time_disjoint", early, late))
            parts.append(("late_to_early", "chronological_time_disjoint", late, early))

    valid = []
    for pid, kind, dl, de in parts:
        if len(dl) < 100 or len(de) < 100:
            continue
        if min(np.bincount(dl["label"].to_numpy(dtype=int), minlength=2)) < 20:
            continue
        if min(np.bincount(de["label"].to_numpy(dtype=int), minlength=2)) < 20:
            continue
        s_dl_raw = _sig_set(dl)
        s_de_raw = _sig_set(de)
        raw_ov_pct = float(np.mean([tuple(r) in s_dl_raw for r in de[FEATURES_5_CORE].to_numpy(dtype=np.float64)]) * 100.0)
        if dedup:
            dl, _ = _dedup_globally_before_split(dl)
            de, _ = _dedup_globally_before_split(de)
            s_dl = _sig_set(dl)
            de = de[[tuple(r) not in s_dl for r in de[FEATURES_5_CORE].to_numpy(dtype=np.float64)]].reset_index(drop=True)
            assert len(_sig_set(dl) & _sig_set(de)) == 0, "LEAKAGE: D_label and D_eval share 5-core row!"
        if kind == "capture_disjoint" or kind == "capture_month_disjoint":
            assert len(set(dl["capture_id"]) & set(de["capture_id"])) == 0, "LEAKAGE: D_label/D_eval share capture!"
        else:
            if pid == "early_to_late":
                assert dl["ts_start"].max() < de["ts_start"].min(), "LEAKAGE: time windows overlap!"
            else:
                assert de["ts_start"].max() < dl["ts_start"].min(), "LEAKAGE: time windows overlap!"
        if len(dl) < 100 or len(de) < 100:
            continue
        if min(np.bincount(dl["label"].to_numpy(dtype=int), minlength=2)) < 15:
            continue
        if min(np.bincount(de["label"].to_numpy(dtype=int), minlength=2)) < 15:
            continue
        valid.append({
            "partition_id": pid,
            "kind": kind,
            "d_label": dl.reset_index(drop=True),
            "d_eval": de.reset_index(drop=True),
            "raw_eval_overlap_pct_before_dedup": round(raw_ov_pct, 2),
        })
    return valid


def run_disjoint_small_label_audit(raw_dfs: dict, splits_by_mode: dict, labs: list[str], tools: list[str], mode: str) -> dict:
    splits = splits_by_mode[mode]
    dedup = (mode == "dedup")
    records = []
    rng = np.random.default_rng(42)

    t_parts_cache = {}
    for tl in labs:
        for tt in tools:
            if (tl, tt) in raw_dfs:
                t_parts_cache[(tl, tt)] = build_disjoint_target_partitions(tl, raw_dfs[(tl, tt)], dedup=dedup)

    for sl in labs:
        for st in tools:
            if (sl, st) not in splits:
                continue
            tr, va, _ = splits[(sl, st)]
            Xtr = tr[FEATURES_5_CORE].to_numpy(dtype=np.float64)
            ytr = tr["label"].to_numpy(dtype=int)
            Xva = va[FEATURES_5_CORE].to_numpy(dtype=np.float64)
            yva = va["label"].to_numpy(dtype=int)
            for model in MODELS:
                clf, _ = fit_unified_model(model, Xtr, ytr, Xva, yva, seed=42) if model != "logistic_regression" else (None, 0.0)
                lr_bundle = None
                if model == "logistic_regression":
                    sc = StandardScaler()
                    lr_c = LogisticRegression(max_iter=500, class_weight="balanced", random_state=42).fit(sc.fit_transform(Xtr), ytr)
                    lr_bundle = (lr_c, sc)

                def _pred(X):
                    if model == "logistic_regression":
                        pr = lr_bundle[0].predict_proba(lr_bundle[1].transform(X))[:, 1]
                        return (pr >= 0.5).astype(int)
                    yp, _, _ = predict_unified(clf, model, X)
                    return yp

                for tl in labs:
                    for tt in tools:
                        if sl == tl and st == tt:
                            continue
                        if tl == sl:
                            continue
                        for part in t_parts_cache.get((tl, tt), []):
                            dl = part["d_label"]
                            de = _cap_stratified(part["d_eval"], MAX_TEST, 42)
                            Xdl = dl[FEATURES_5_CORE].to_numpy(dtype=np.float64)
                            ydl = dl["label"].to_numpy(dtype=int)
                            Xde = de[FEATURES_5_CORE].to_numpy(dtype=np.float64)
                            yde = de["label"].to_numpy(dtype=int)

                            yp_dl = _pred(Xdl)
                            yp_de = _pred(Xde)
                            true_m = compute_classification_metrics(yde, yp_de, yp_de.astype(float))
                            unsafe = int((true_m["mcc"] < -0.10) or (true_m["fpr"] > 0.35))
                            unlab = _unlabeled_shift_scores(Xtr, Xde, seed=42)

                            k_scores = {}
                            for k in (10, 25, 50, 100):
                                if k > len(dl):
                                    continue
                                hits = 0
                                for _ in range(20):
                                    idx = rng.choice(len(dl), size=k, replace=False)
                                    yk = ydl[idx]
                                    pk = yp_dl[idx]
                                    if len(np.unique(yk)) < 2:
                                        neg_i = pk[yk == 0]
                                        fpr_k = float(np.mean(neg_i)) if len(neg_i) else 0.0
                                        flag = (fpr_k > 0.35)
                                    else:
                                        mk = float(matthews_corrcoef(yk, pk))
                                        neg_i = pk[yk == 0]
                                        fpr_k = float(np.mean(neg_i)) if len(neg_i) else 0.0
                                        flag = (mk < -0.10) or (fpr_k > 0.35)
                                    hits += int(flag)
                                k_scores[str(k)] = hits / 20.0
                            records.append({
                                "src": f"{sl}__{st}",
                                "tgt": f"{tl}__{tt}",
                                "partition": part["partition_id"],
                                "split_kind": part["kind"],
                                "raw_overlap_pct_before_dedup": part["raw_eval_overlap_pct_before_dedup"],
                                "model": model,
                                "d_label_n": int(len(dl)),
                                "d_eval_n": int(len(de)),
                                "true_eval_mcc": true_m["mcc"],
                                "true_eval_fpr": true_m["fpr"],
                                "unsafe": unsafe,
                                "k_flag_rate": k_scores,
                                **unlab,
                            })

    ys = np.array([r["unsafe"] for r in records], dtype=int)
    summary = {
        "mode": mode,
        "n_transfer_partition_model_rows": int(len(records)),
        "unsafe_count": int(ys.sum()),
        "safe_count": int(len(ys) - ys.sum()),
        "unsafe_rate": round(float(ys.mean()), 4) if len(ys) else 0.0,
        "detectors": {},
    }
    if len(np.unique(ys)) == 2:
        for k in ("10", "25", "50", "100"):
            sc_v = np.array([r["k_flag_rate"].get(k, np.nan) for r in records], dtype=float)
            ok = ~np.isnan(sc_v)
            if ok.sum() > 10 and len(np.unique(ys[ok])) == 2:
                summary["detectors"][f"labeled_k{k}"] = {
                    "auroc": round(float(roc_auc_score(ys[ok], sc_v[ok])), 4),
                    "tpr_at_0.5": round(float(np.mean(sc_v[ok & (ys == 1)] >= 0.5)), 4),
                    "fpr_at_0.5": round(float(np.mean(sc_v[ok & (ys == 0)] >= 0.5)), 4),
                }
        for name in ("mmd", "ks_mean", "rank_w1_mean", "psri_pf"):
            sc_v = np.array([r[name] for r in records], dtype=float)
            summary["detectors"][name] = {
                "auroc": round(float(roc_auc_score(ys, sc_v)), 4),
            }
    return {"summary": summary, "rows": records}


def run_mode(raw_dfs: dict, labs: list[str], tools: list[str], mode: str):
    dedup = (mode == "dedup")
    print(f"\n================ MODE: {mode.upper()} ================")
    splits = {}
    split_stats = {}
    for lab in labs:
        for t in tools:
            if (lab, t) not in raw_dfs:
                continue
            sp, st = build_splits_strict(raw_dfs[(lab, t)], dedup=dedup, seed=42)
            split_stats[f"{lab}__{t}"] = st
            if sp is not None:
                splits[(lab, t)] = sp
                print(
                    f"  {lab}__{t}: n_raw={st['n_raw']:,} -> {st['n_after_dedup']:,} "
                    f"(drop={st['dedup_removed_pct']}%, tr_te_ov={st['cross_split_5core_overlap']['test_rows_seen_in_train_pct']}%)"
                )
            else:
                print(f"  {lab}__{t}: SKIPPED (insufficient class counts after {mode})")

    matrix_cells = []
    low_prev_examples = {}
    reversal_candidates = []

    for sl in labs:
        for st in tools:
            if (sl, st) not in splits:
                continue
            tr, va, _ = splits[(sl, st)]
            for tl in labs:
                for tt in tools:
                    if (tl, tt) not in splits:
                        continue
                    _, _, te = splits[(tl, tt)]
                    same_lab = (sl == tl)
                    same_tool = (st == tt)
                    if same_lab and same_tool:
                        cat = "within_lab"
                    elif same_lab and not same_tool:
                        cat = "same_lab_cross_tool"
                    elif (not same_lab) and same_tool:
                        cat = "cross_lab_same_tool"
                    else:
                        cat = "cross_lab_cross_tool"
                    for m in MODELS:
                        res, (yp, ypr, yte) = _eval_cell(tr, va, te, m)
                        cell = {
                            "src_lab": sl, "src_tool": st,
                            "tgt_lab": tl, "tgt_tool": tt,
                            "category": cat, "model": m, **res,
                        }
                        matrix_cells.append(cell)
                        if cat == "cross_lab_same_tool" and st == "zeek_7_0_5_ip" and m == "random_forest":
                            low_prev_examples[f"{sl}_to_{tl}"] = _low_prevalence_stats(yte, yp)
                        if (not same_lab or not same_tool) and m == "random_forest" and (
                            res["mcc"] < -0.25 or (same_tool and st in ("zeek_7_0_5_ip", "nfstream_6_6_0_frame", "cicflowmeter_0_5_0"))
                        ):
                            reversal_candidates.append((sl, st, tl, tt, res["mcc"]))

    agg = {}
    for cat in ("within_lab", "same_lab_cross_tool", "cross_lab_same_tool", "cross_lab_cross_tool"):
        sub = [c for c in matrix_cells if c["category"] == cat]
        if not sub:
            continue
        mccs = [c["mcc"] for c in sub]
        rocs = [c["roc_auc"] for c in sub if c["roc_auc"] is not None]
        fprs = [c["fpr"] for c in sub]
        by_model = {}
        for m in MODELS:
            sm = [c["mcc"] for c in sub if c["model"] == m]
            if sm:
                by_model[m] = {"n": len(sm), "mcc_mean": round(float(np.mean(sm)), 4), "mcc_ci95": _boot_ci(sm)}
        agg[cat] = {
            "n_cells": len(sub),
            "mcc_mean": round(float(np.mean(mccs)), 4),
            "mcc_median": round(float(np.median(mccs)), 4),
            "mcc_ci95": _boot_ci(mccs),
            "roc_auc_mean": round(float(np.mean(rocs)), 4) if rocs else None,
            "fpr_mean": round(float(np.mean(fprs)), 4),
            "catastrophic_fail_rate": round(float(np.mean([(c["mcc"] < -0.10 or c["fpr"] > 0.35) for c in sub])), 4),
            "by_model": by_model,
        }

    cross_lab_by_tool = {}
    for t in tools:
        sub = [c for c in matrix_cells if c["category"] == "cross_lab_same_tool" and c["src_tool"] == t]
        if sub:
            mccs = [c["mcc"] for c in sub]
            cross_lab_by_tool[t] = {
                "n_cells": len(sub),
                "mcc_mean": round(float(np.mean(mccs)), 4),
                "mcc_median": round(float(np.median(mccs)), 4),
                "mcc_ci95": _boot_ci(mccs),
                "fpr_mean": round(float(np.mean([c["fpr"] for c in sub])), 4),
            }

    controls = []
    for sl in labs:
        if (sl, "zeek_7_0_5_ip") not in splits:
            continue
        tr, va, te_same = splits[(sl, "zeek_7_0_5_ip")]
        for ctl_model, shuf in [("dummy_majority", False), ("single_feat_bytes", False), ("random_forest", True)]:
            r_in, _ = _eval_cell(tr, va, te_same, ctl_model, shuffle_labels=shuf)
            controls.append({"src": sl, "tgt": sl, "control": f"{ctl_model}{'_shuffled' if shuf else ''}", **r_in})
            for tl in labs:
                if tl == sl or (tl, "zeek_7_0_5_ip") not in splits:
                    continue
                _, _, te_out = splits[(tl, "zeek_7_0_5_ip")]
                r_out, _ = _eval_cell(tr, va, te_out, ctl_model, shuffle_labels=shuf)
                controls.append({"src": sl, "tgt": tl, "control": f"{ctl_model}{'_shuffled' if shuf else ''}", **r_out})

    return {
        "split_stats": split_stats,
        "aggregates": agg,
        "cross_lab_same_tool_by_tool": cross_lab_by_tool,
        "matrix_cells": matrix_cells,
        "controls_zeek_ip": controls,
        "low_prevalence_zeek_ip_rf": low_prev_examples,
    }, splits, reversal_candidates


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--labs", nargs="+", default=["lab1_ctu_iot23", "lab2_farmflow", "lab3_dapt2020_asu"])
    ap.add_argument("--tools", nargs="+", default=ALL_TOOLS)
    args = ap.parse_args()

    t0 = time.time()
    raw_dfs = {}
    avail_labs = []
    for lab in args.labs:
        found_any = False
        for t in args.tools:
            p = PARQUET_DIR / f"{lab}__{t}.parquet"
            if p.exists():
                raw_dfs[(lab, t)] = pd.read_parquet(p)
                found_any = True
        if found_any:
            avail_labs.append(lab)
    print(f"Loaded {len(raw_dfs)} real-tool Parquets across labs={avail_labs}")

    modes_out = {}
    splits_by_mode = {}
    rev_cands = {}
    for mode in ("raw", "dedup"):
        res, sp, rc = run_mode(raw_dfs, avail_labs, args.tools, mode)
        modes_out[mode] = res
        splits_by_mode[mode] = sp
        rev_cands[mode] = rc
        OUT_STUDY.parent.mkdir(parents=True, exist_ok=True)
        with open(OUT_STUDY.with_suffix(".partial.json"), "w") as f:
            json.dump({"modes": modes_out}, f, indent=2)

    print("\n================ DISJOINT SMALL-LABEL AUDIT ================")
    audits = {}
    for mode in ("raw", "dedup"):
        a = run_disjoint_small_label_audit(raw_dfs, splits_by_mode, avail_labs, args.tools, mode)
        audits[mode] = a
        print(f"  [{mode}] n={a['summary']['n_transfer_partition_model_rows']} unsafe={a['summary']['unsafe_count']} detectors={a['summary']['detectors']}")

    print("\n================ REVERSAL DIAGNOSIS (ITEM 5) ================")
    seen_pairs = set()
    diags = []
    for mode in ("dedup", "raw"):
        cands_sorted = sorted(rev_cands[mode], key=lambda x: x[4])
        for sl, st, tl, tt, mcc in cands_sorted:
            key = (mode, sl, st, tl, tt)
            if key in seen_pairs:
                continue
            seen_pairs.add(key)
            if mode == "raw" and mcc >= -0.35:
                continue
            tr, va, _ = splits_by_mode[mode][(sl, st)]
            _, _, te = splits_by_mode[mode][(tl, tt)]
            d = diagnose_transfer(tr, va, te, f"[{mode}] {sl}__{st} -> {tl}__{tt}")
            d["mode"] = mode
            d["src"] = f"{sl}__{st}"
            d["tgt"] = f"{tl}__{tt}"
            diags.append(d)
            rf_m = d["models_seed42"]["random_forest"]["mcc"]
            print(f"  {d['pair']}: RF_MCC={rf_m}, flips={d['flipped_features']}")

    study_payload = {
        "protocol": "configs/v11_real_tools_protocol.yaml",
        "synthetic_lab_removed": True,
        "labs_evaluated": avail_labs,
        "tools_evaluated": args.tools,
        "models": MODELS,
        "seeds": SEEDS,
        "runtime_s": round(time.time() - t0, 1),
        "modes": modes_out,
        "disjoint_small_label_audit": {
            "raw_summary": audits["raw"]["summary"],
            "dedup_summary": audits["dedup"]["summary"],
            "dedup_rows": audits["dedup"]["rows"],
            "raw_rows": audits["raw"]["rows"],
        },
    }
    OUT_STUDY.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_STUDY, "w") as f:
        json.dump(study_payload, f, indent=2)
    with open(OUT_REVERSALS, "w") as f:
        json.dump({"diagnoses": diags}, f, indent=2)
    print(f"\nSaved study: {OUT_STUDY}")
    print(f"Saved reversals: {OUT_REVERSALS}")


if __name__ == "__main__":
    main()
