"""Evaluation metrics, operational deployment metrics, bootstrap CIs, McNemar, and distribution shift diagnostics."""

import numpy as np
from scipy import stats
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    balanced_accuracy_score,
    confusion_matrix,
    f1_score,
    matthews_corrcoef,
    precision_score,
    recall_score,
    roc_auc_score,
)


def compute_classification_metrics(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    y_prob: np.ndarray,
    raw_score: np.ndarray | None = None,
) -> dict:
    """Compute binary classification, chance-corrected, operational, and ranking metrics."""
    cm = confusion_matrix(y_true, y_pred, labels=[0, 1])
    tn, fp, fn, tp = cm.ravel()
    unique_classes = len(np.unique(y_true))

    roc_auc = float(roc_auc_score(y_true, y_prob)) if unique_classes > 1 else None
    pr_auc = float(average_precision_score(y_true, y_prob)) if unique_classes > 1 else None
    roc_raw = (
        float(roc_auc_score(y_true, raw_score))
        if (raw_score is not None and unique_classes > 1)
        else None
    )

    fpr = float(fp / (fp + tn)) if (fp + tn) > 0 else 0.0
    ppr = float(np.mean(y_pred))
    alerts_per_10k = float(10000.0 * ppr)

    # Precision@K where K = 1000 and K = n_positives
    order = np.argsort(-y_prob)
    y_sorted = y_true[order]
    k_1000 = min(1000, len(y_sorted))
    p_at_1000 = float(np.mean(y_sorted[:k_1000])) if k_1000 > 0 else 0.0
    n_pos = int(np.sum(y_true == 1))
    p_at_pos = float(np.mean(y_sorted[:n_pos])) if n_pos > 0 else 0.0

    return {
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "precision": float(precision_score(y_true, y_pred, zero_division=0)),
        "recall": float(recall_score(y_true, y_pred, zero_division=0)),
        "f1": float(f1_score(y_true, y_pred, zero_division=0)),
        "mcc": float(matthews_corrcoef(y_true, y_pred)),
        "balanced_accuracy": float(balanced_accuracy_score(y_true, y_pred)),
        "fpr": fpr,
        "ppr": ppr,
        "alerts_per_10k": alerts_per_10k,
        "precision_at_1000": p_at_1000,
        "precision_at_k_pos": p_at_pos,
        "roc_auc": roc_auc,
        "pr_auc": pr_auc,
        "roc_auc_raw_score": roc_raw,
        "prevalence": float(np.mean(y_true)),
        "confusion_matrix": {
            "tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp),
            "matrix": [[int(tn), int(fp)], [int(fn), int(tp)]],
        },
    }


def all_positive_reference(y_true: np.ndarray) -> dict:
    """Closed-form metrics of a trivial all-positive classifier at prevalence pi."""
    pi = float(np.mean(y_true))
    return {
        "prevalence": pi,
        "f1": float((2.0 * pi) / (1.0 + pi)) if pi > 0 else 0.0,
        "mcc": 0.0,
        "balanced_accuracy": 0.5,
        "fpr": 1.0,
        "ppr": 1.0,
        "alerts_per_10k": 10000.0,
        "roc_auc": 0.5,
        "pr_auc": pi,
        "precision": pi,
        "recall": 1.0,
    }


def exact_threshold_search(y_true: np.ndarray, scores: np.ndarray) -> dict:
    """Scan all distinct score thresholds cleanly without divide warnings."""
    order = np.argsort(-scores)
    y_s = y_true[order]
    scores_s = scores[order]

    total_p = int(np.sum(y_true == 1))
    total_n = int(len(y_true) - total_p)

    tp_cum = np.cumsum(y_s == 1)
    fp_cum = np.cumsum(y_s == 0)

    distinct = np.where(scores_s[:-1] != scores_s[1:])[0]
    idx = np.concatenate([distinct, [len(scores_s) - 1]])

    tp = np.concatenate([[0], tp_cum[idx]]).astype(np.float64)
    fp = np.concatenate([[0], fp_cum[idx]]).astype(np.float64)
    fn = total_p - tp
    tn = total_n - fp
    th = np.concatenate([[scores_s[0] + 1e-9], scores_s[idx]])

    denom = 2.0 * tp + fp + fn
    f1 = np.divide(2.0 * tp, denom, out=np.zeros_like(tp), where=denom > 0)

    mcc_den = np.sqrt((tp + fp) * (tp + fn) * (tn + fp) * (tn + fn))
    mcc_num = (tp * tn) - (fp * fn)
    mcc = np.divide(mcc_num, mcc_den, out=np.zeros_like(tp), where=mcc_den > 0)

    tpr = np.divide(tp, total_p, out=np.zeros_like(tp), where=total_p > 0)
    tnr = np.divide(tn, total_n, out=np.zeros_like(tp), where=total_n > 0)
    fpr = np.divide(fp, total_n, out=np.zeros_like(tp), where=total_n > 0)
    ba = 0.5 * (tpr + tnr)
    ppr = (tp + fp) / len(y_true)
    prec = np.divide(tp, tp + fp, out=np.zeros_like(tp), where=(tp + fp) > 0)

    def _pack(i: int) -> dict:
        return {
            "th": float(th[i]),
            "f1": float(f1[i]),
            "mcc": float(mcc[i]),
            "ba": float(ba[i]),
            "fpr": float(fpr[i]),
            "ppr": float(ppr[i]),
            "precision": float(prec[i]),
            "recall": float(tpr[i]),
        }

    return {"best_f1": _pack(int(np.argmax(f1))), "best_mcc": _pack(int(np.argmax(mcc)))}


def eval_at_threshold(y_true: np.ndarray, scores: np.ndarray, threshold: float) -> dict:
    preds = (scores >= threshold).astype(int)
    cm = confusion_matrix(y_true, preds, labels=[0, 1])
    tn, fp, _, _ = cm.ravel()
    return {
        "th": float(threshold),
        "f1": float(f1_score(y_true, preds, zero_division=0)),
        "mcc": float(matthews_corrcoef(y_true, preds)),
        "ba": float(balanced_accuracy_score(y_true, preds)),
        "fpr": float(fp / (fp + tn)) if (fp + tn) > 0 else 0.0,
        "ppr": float(np.mean(preds)),
        "precision": float(precision_score(y_true, preds, zero_division=0)),
        "recall": float(recall_score(y_true, preds, zero_division=0)),
    }


def bayesian_prevalence_adjust(
    probs: np.ndarray, pi_source: float, pi_target: float, eps: float = 1e-12
) -> np.ndarray:
    p = np.clip(probs, eps, 1.0 - eps)
    pi_s = np.clip(pi_source, eps, 1.0 - eps)
    pi_t = np.clip(pi_target, eps, 1.0 - eps)
    odds = p / (1.0 - p)
    rho = (pi_t / (1.0 - pi_t)) * ((1.0 - pi_s) / pi_s)
    adj_odds = odds * rho
    return adj_odds / (1.0 + adj_odds)


def bootstrap_metric_cis(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    y_prob: np.ndarray,
    n_boot: int = 1000,
    seed: int = 42,
) -> dict:
    """Compute 1,000-resample stratified bootstrap 95% CIs on fixed test predictions."""
    rng = np.random.RandomState(seed)
    pos_idx = np.where(y_true == 1)[0]
    neg_idx = np.where(y_true == 0)[0]

    # Subsample cleanly if > 100k test rows for fast O(N) vectorized CIs, otherwise full test set
    n_pos_draw = min(len(pos_idx), 25000)
    n_neg_draw = min(len(neg_idx), 25000)
    prop_scale = len(pos_idx) / max(1, n_pos_draw)

    f1s, mccs, bas = [], [], []
    for _ in range(n_boot):
        pi = rng.choice(pos_idx, size=n_pos_draw, replace=True)
        ni = rng.choice(neg_idx, size=n_neg_draw, replace=True)
        tp = float(np.sum(y_pred[pi] == 1)) * prop_scale
        fn = float(np.sum(y_pred[pi] == 0)) * prop_scale
        fp = float(np.sum(y_pred[ni] == 1)) * (len(neg_idx) / max(1, n_neg_draw))
        tn = float(np.sum(y_pred[ni] == 0)) * (len(neg_idx) / max(1, n_neg_draw))

        f1_d = 2 * tp + fp + fn
        f1s.append((2 * tp / f1_d) if f1_d > 0 else 0.0)
        mcc_d = np.sqrt((tp + fp) * (tp + fn) * (tn + fp) * (tn + fn))
        mccs.append(((tp * tn - fp * fn) / mcc_d) if mcc_d > 0 else 0.0)
        tpr = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        tnr = tn / (tn + fp) if (tn + fp) > 0 else 0.0
        bas.append(0.5 * (tpr + tnr))

    def _ci(arr):
        return [round(float(np.percentile(arr, 2.5)), 4), round(float(np.percentile(arr, 97.5)), 4)]

    return {"f1_ci95": _ci(f1s), "mcc_ci95": _ci(mccs), "ba_ci95": _ci(bas)}


def pooled_multiseed_bootstrap_cis(
    y_true: np.ndarray,
    preds_by_seed: list[np.ndarray],
    n_boot: int = 1000,
    cluster_ids: np.ndarray | None = None,
    seed: int = 42,
) -> dict:
    """Compute 1,000-resample 5-seed pooled 95% CIs (IP-cluster bootstrap when cluster_ids provided)."""
    rng = np.random.RandomState(seed)
    P = np.stack(preds_by_seed, axis=0)  # (S, N)
    S = P.shape[0]
    f1s, mccs, bas = [], [], []

    if cluster_ids is not None:
        uniq_clusters, inv = np.unique(cluster_ids, return_inverse=True)
        n_c = len(uniq_clusters)
        c_pos = np.bincount(inv[y_true == 1], minlength=n_c).astype(np.float64)
        c_neg = np.bincount(inv[y_true == 0], minlength=n_c).astype(np.float64)
        c_tp = np.stack([np.bincount(inv[y_true == 1], weights=P[s, y_true == 1], minlength=n_c) for s in range(S)], axis=0)
        c_fp = np.stack([np.bincount(inv[y_true == 0], weights=P[s, y_true == 0], minlength=n_c) for s in range(S)], axis=0)
        c_fn = c_pos[None, :] - c_tp
        c_tn = c_neg[None, :] - c_fp

        for _ in range(n_boot):
            idx = rng.randint(0, n_c, size=n_c)
            counts = np.bincount(idx, minlength=n_c).astype(np.float64)
            tp = c_tp @ counts
            fn = c_fn @ counts
            fp = c_fp @ counts
            tn = c_tn @ counts
            f1_s = np.divide(2 * tp, 2 * tp + fp + fn, out=np.zeros(S), where=(2 * tp + fp + fn) > 0)
            mcc_den = np.sqrt((tp + fp) * (tp + fn) * (tn + fp) * (tn + fn))
            mcc_s = np.divide(tp * tn - fp * fn, mcc_den, out=np.zeros(S), where=mcc_den > 0)
            tpr = np.divide(tp, tp + fn, out=np.zeros(S), where=(tp + fn) > 0)
            tnr = np.divide(tn, tn + fp, out=np.zeros(S), where=(tn + fp) > 0)
            ba_s = 0.5 * (tpr + tnr)
            f1s.append(float(np.mean(f1_s)))
            mccs.append(float(np.mean(mcc_s)))
            bas.append(float(np.mean(ba_s)))
    else:
        pos_idx = np.where(y_true == 1)[0]
        neg_idx = np.where(y_true == 0)[0]
        n_pos_draw = min(len(pos_idx), 25000)
        n_neg_draw = min(len(neg_idx), 25000)
        pos_scale = len(pos_idx) / max(1, n_pos_draw)
        neg_scale = len(neg_idx) / max(1, n_neg_draw)
        for _ in range(n_boot):
            pi = rng.choice(pos_idx, size=n_pos_draw, replace=True)
            ni = rng.choice(neg_idx, size=n_neg_draw, replace=True)
            tp = np.sum(P[:, pi] == 1, axis=1).astype(np.float64) * pos_scale
            fn = np.sum(P[:, pi] == 0, axis=1).astype(np.float64) * pos_scale
            fp = np.sum(P[:, ni] == 1, axis=1).astype(np.float64) * neg_scale
            tn = np.sum(P[:, ni] == 0, axis=1).astype(np.float64) * neg_scale
            f1_s = np.divide(2 * tp, 2 * tp + fp + fn, out=np.zeros(S), where=(2 * tp + fp + fn) > 0)
            mcc_den = np.sqrt((tp + fp) * (tp + fn) * (tn + fp) * (tn + fn))
            mcc_s = np.divide(tp * tn - fp * fn, mcc_den, out=np.zeros(S), where=mcc_den > 0)
            tpr = np.divide(tp, tp + fn, out=np.zeros(S), where=(tp + fn) > 0)
            tnr = np.divide(tn, tn + fp, out=np.zeros(S), where=(tn + fp) > 0)
            ba_s = 0.5 * (tpr + tnr)
            f1s.append(float(np.mean(f1_s)))
            mccs.append(float(np.mean(mcc_s)))
            bas.append(float(np.mean(ba_s)))

    def _ci(arr):
        return [round(float(np.percentile(arr, 2.5)), 4), round(float(np.percentile(arr, 97.5)), 4)]

    return {"f1_ci95": _ci(f1s), "mcc_ci95": _ci(mccs), "ba_ci95": _ci(bas)}


def mcnemar_test(y_true: np.ndarray, pred_a: np.ndarray, pred_b: np.ndarray) -> dict:
    """Edwards continuity-corrected paired McNemar test on dichotomous predictions."""
    ca = pred_a == y_true
    cb = pred_b == y_true
    b = int(np.sum(ca & ~cb))
    c = int(np.sum(~ca & cb))
    disc = b + c
    if disc == 0:
        return {"b": 0, "c": 0, "chi2": 0.0, "p_value": 1.0}
    chi2 = float((abs(b - c) - 1.0) ** 2 / disc)
    p_val = float(stats.chi2.sf(chi2, df=1))
    return {"b": b, "c": c, "discordant": disc, "chi2": round(chi2, 4), "p_value": p_val}


def feature_shift_diagnostics(X_src: np.ndarray, X_tgt: np.ndarray, feature_names: list[str]) -> list[dict]:
    """Compute per-feature standardized Wasserstein-1 distance and two-sample KS statistic (skipping constant source cols)."""
    out = []
    for i, feat in enumerate(feature_names):
        s_col = X_src[:, i]
        t_col = X_tgt[:, i]
        mu_s, sd_s = float(np.mean(s_col)), float(np.std(s_col))
        mu_t, sd_t = float(np.mean(t_col)), float(np.std(t_col))
        ks_stat, ks_p = stats.ks_2samp(s_col, t_col)
        valid_std = (sd_s > 1e-9) and (sd_t > 1e-9)
        if valid_std:
            w1_norm = round(float(stats.wasserstein_distance((s_col - mu_s) / sd_s, (t_col - mu_s) / sd_s)), 4)
        else:
            w1_norm = None
        out.append({
            "feature": feat,
            "src_mean": mu_s,
            "src_std": sd_s,
            "tgt_mean": mu_t,
            "tgt_std": sd_t,
            "non_constant_both": bool(valid_std),
            "wasserstein_standardized": w1_norm,
            "ks_statistic": round(float(ks_stat), 4),
            "ks_p_value": float(ks_p),
        })
    return sorted(out, key=lambda d: (d["wasserstein_standardized"] is not None, d["wasserstein_standardized"] or d["ks_statistic"]), reverse=True)
