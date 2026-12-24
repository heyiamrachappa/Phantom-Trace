"""PhantomTrace Shift-Risk Index (PSRI) & competing label-free shift detectors.

Strictly isolates target test labels (zero y_target access in any computation).
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.stats import ks_2samp, spearmanr, wasserstein_distance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

from .metrics import kish_effective_sample_size


def _rank_ecdf_transform(x_ref: np.ndarray, x_query: np.ndarray) -> np.ndarray:
    ref_sorted = np.sort(x_ref)
    return np.searchsorted(ref_sorted, x_query, side="right") / max(1, len(ref_sorted))


def compute_mmd_rbf(Xs: np.ndarray, Xt: np.ndarray, max_n: int = 1500, seed: int = 42) -> float:
    """Bounded unbiased squared RBF MMD estimator in ECDF rank space."""
    rng = np.random.default_rng(seed)
    idx_s = rng.choice(len(Xs), size=min(len(Xs), max_n), replace=False)
    idx_t = rng.choice(len(Xt), size=min(len(Xt), max_n), replace=False)
    A = Xs[idx_s]
    B = Xt[idx_t]
    # Rank-normalize per column on A for bounded scale invariance
    Ar = np.column_stack([_rank_ecdf_transform(Xs[:, j], A[:, j]) for j in range(Xs.shape[1])])
    Br = np.column_stack([_rank_ecdf_transform(Xs[:, j], B[:, j]) for j in range(Xs.shape[1])])
    Z = np.vstack([Ar, Br])
    # Median heuristic bandwidth
    pair = np.sum((Z[:300, None, :] - Z[None, :300, :]) ** 2, axis=2)
    med = float(np.median(pair))
    gamma = 1.0 / max(med, 1e-4)

    def _kmean(U, V):
        d2 = np.sum((U[:, None, :] - V[None, :, :]) ** 2, axis=2)
        return float(np.mean(np.exp(-gamma * d2)))

    mmd2 = _kmean(Ar, Ar) + _kmean(Br, Br) - 2.0 * _kmean(Ar, Br)
    return float(max(0.0, np.sqrt(max(0.0, mmd2))))


def compute_psri_data_profile(
    df_source_train: pd.DataFrame,
    df_target_unlabeled: pd.DataFrame,
    feature_cols: list[str],
    cluster_ids_target: np.ndarray | None = None,
    feature_weights: np.ndarray | None = None,
    seed: int = 42,
) -> dict:
    """Compute strictly label-free PSRI data components and competitor shift baselines."""
    rng = np.random.default_rng(seed)
    X_s_full = df_source_train[feature_cols].to_numpy(dtype=np.float64)
    X_t_full = df_target_unlabeled[feature_cols].to_numpy(dtype=np.float64)

    d = len(feature_cols)
    if feature_weights is None:
        w = np.full(d, 1.0 / d, dtype=np.float64)
    else:
        w = np.asarray(feature_weights, dtype=np.float64)
        w = np.maximum(w, 0.0)
        w = (w / w.sum()) if w.sum() > 0 else np.full(d, 1.0 / d)

    # Subsample deterministically for fast O(N log N) empirical shift estimates
    Xs = X_s_full[rng.choice(len(X_s_full), size=min(len(X_s_full), 15000), replace=False)]
    Xt = X_t_full[rng.choice(len(X_t_full), size=min(len(X_t_full), 25000), replace=False)]

    # Axis A: Schema & Zero-Inflation Support Mismatch
    sd_s = np.std(X_s_full, axis=0)
    sd_t = np.std(X_t_full, axis=0)
    const_mask = ((sd_s < 1e-9) & (sd_t >= 1e-9)) | ((sd_s >= 1e-9) & (sd_t < 1e-9))
    r_schema = float(np.sum(w * const_mask.astype(np.float64)))
    nz_s = np.mean(X_s_full != 0, axis=0)
    nz_t = np.mean(X_t_full != 0, axis=0)
    r_supp = float(np.sum(w * np.abs(nz_s - nz_t)))
    r_axis_a = max(r_schema, r_supp)

    # Axis B: Scale-Free Bounded ECDF-Wasserstein, OOD Tail Excursion, Rank-Covariance, KS, C2ST, MMD
    ks_vals, w1_vals, ood_vals = [], [], []
    Rs = np.zeros_like(Xs)
    Rt = np.zeros_like(Xt)
    for j in range(d):
        s_col, t_col = Xs[:, j], Xt[:, j]
        ks_vals.append(float(ks_2samp(s_col, t_col).statistic))
        u_s = _rank_ecdf_transform(s_col, s_col)
        u_t = _rank_ecdf_transform(s_col, t_col)
        Rs[:, j] = u_s
        Rt[:, j] = u_t
        w1_vals.append(min(1.0, 2.0 * float(wasserstein_distance(u_s, u_t))))
        q01, q99 = np.quantile(s_col, [0.01, 0.99])
        ood_vals.append(float(np.mean((t_col < q01) | (t_col > q99))))

    r_ks = float(np.sum(w * np.array(ks_vals)))
    r_w1 = float(np.sum(w * np.array(w1_vals)))
    r_ood = float(np.sum(w * np.array(ood_vals)))
    r_cov = float(min(1.0, np.linalg.norm(np.cov(Rs, rowvar=False) - np.cov(Rt, rowvar=False), ord="fro") / (d + 1e-12)))

    # C2ST domain discriminator AUC in rank-ECDF space (bounded 2*(AUC-0.5) in [0,1])
    Z_d = np.vstack([Rs[:5000], Rt[:5000]])
    y_d = np.concatenate([np.zeros(min(5000, len(Rs))), np.ones(min(5000, len(Rt)))])
    perm = rng.permutation(len(y_d))
    h = len(y_d) // 2
    clf_d = LogisticRegression(max_iter=300, C=1.0).fit(Z_d[perm[:h]], y_d[perm[:h]])
    p_d = clf_d.predict_proba(Z_d[perm[h:]])[:, 1]
    c2st = float(max(0.0, 2.0 * (roc_auc_score(y_d[perm[h:]], p_d) - 0.5)))

    mmd_rbf = compute_mmd_rbf(Xs, Xt, max_n=1200, seed=seed)

    # Composite Weight-Free Shift Indices via Noisy-OR (Probabilistic Union):
    #   Eq. (1a) PSRI_Orig: includes support-gap r_supp inside r_axis_a = max(r_schema, r_supp)
    #   Eq. (1b) PSRI_PF  : Prior-Free variant replacing r_axis_a with variance-collapse r_schema
    r_data_nor = float(1.0 - (1.0 - r_axis_a) * (1.0 - r_w1) * (1.0 - r_ood))
    r_data_nor_pf = float(1.0 - (1.0 - r_schema) * (1.0 - r_w1) * (1.0 - r_ood))
    r_data_max = float(max(r_axis_a, r_w1, r_ood))

    # Axis C: Evaluation Fragility / Dependency Risk (strictly separated from shift!)
    uniq_t = len(df_target_unlabeled[feature_cols].drop_duplicates())
    r_dup = float(1.0 - (uniq_t / max(1, len(df_target_unlabeled))))
    if cluster_ids_target is not None:
        kinfo = kish_effective_sample_size(cluster_ids_target)
        r_clust = float(1.0 - (kinfo["kish_n_eff"] / max(1, kinfo["n_clusters"])))
        kish_neff = kinfo["kish_n_eff"]
    else:
        r_clust = r_dup
        kish_neff = float(uniq_t)
    r_fragility = float(max(r_dup, r_clust))

    return {
        "r_schema": round(r_schema, 4),
        "r_supp": round(r_supp, 4),
        "r_axis_a": round(r_axis_a, 4),
        "r_w1": round(r_w1, 4),
        "r_ood": round(r_ood, 4),
        "r_cov": round(r_cov, 4),
        "r_data_nor": round(r_data_nor, 4),
        "r_data_nor_pf": round(r_data_nor_pf, 4),
        "r_data_max": round(r_data_max, 4),
        "baseline_ks": round(r_ks, 4),
        "baseline_c2st": round(c2st, 4),
        "baseline_mmd": round(mmd_rbf, 4),
        "r_dup": round(r_dup, 4),
        "r_clust": round(r_clust, 4),
        "r_fragility": round(r_fragility, 4),
        "kish_n_eff_est": kish_neff,
    }


def compute_psri_model_score_shift(
    y_prob_val: np.ndarray,
    y_pred_val: np.ndarray,
    y_prob_target: np.ndarray,
    y_pred_target: np.ndarray,
) -> dict:
    """Axis D + BBSD baseline using ONLY unlabeled validation and target prediction outputs."""
    p_s = np.clip(np.asarray(y_prob_val, dtype=np.float64), 0.0, 1.0)
    p_t = np.clip(np.asarray(y_prob_target, dtype=np.float64), 0.0, 1.0)
    pi_s_hat = float(np.mean(y_pred_val))
    pi_t_hat = float(np.mean(y_pred_target))

    delta_ppr_signed = pi_t_hat - pi_s_hat
    norm_denom = max(pi_s_hat, 1.0 - pi_s_hat, 1e-6)
    ppr_shift_mag = min(1.0, abs(delta_ppr_signed) / norm_denom)
    r_score_w1 = float(wasserstein_distance(p_s, p_t))
    bbsd_ks = float(ks_2samp(p_s, p_t).statistic)
    sat_low = float(np.mean(p_t < 1e-6))
    sat_high = float(np.mean(p_t > 1.0 - 1e-6))

    return {
        "pi_s_hat": round(pi_s_hat, 4),
        "pi_t_hat": round(pi_t_hat, 4),
        "delta_ppr_signed": round(delta_ppr_signed, 4),
        "ppr_shift_mag": round(ppr_shift_mag, 4),
        "r_score_w1": round(r_score_w1, 4),
        "baseline_bbsd_ks": round(bbsd_ks, 4),
        "sat_low_1e6": round(sat_low, 4),
        "sat_high_1e6": round(sat_high, 4),
    }


def recommend_psri_action(psri_data: dict, psri_score: dict | None = None) -> str:
    """Interpretable 3-regime decision-gating rule (Deploy / Adapt+Q / Abstain) using only unlabeled stats."""
    if psri_data["r_data_nor"] >= 0.85 or psri_data["r_supp"] >= 0.30:
        return "abstain"
    if psri_data["r_schema"] >= 0.25:
        return "mask_to_common_support"
    if psri_data["r_data_nor"] < 0.25 and (psri_score is None or abs(psri_score["delta_ppr_signed"]) < 0.20):
        return "deploy_direct"
    return "adapt_coral_q"
