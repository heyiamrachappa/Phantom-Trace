"""Unified statistical inference: Kish N_eff, cluster/dedup bootstrap, Holm-Bonferroni McNemar, LOCO stats."""

from __future__ import annotations

import numpy as np
from scipy import stats

from .metrics import kish_effective_sample_size, mcnemar_test, pooled_multiseed_bootstrap_cis


def holm_bonferroni(p_values: list[float]) -> list[float]:
    """Step-down Holm-Bonferroni multiplicity correction."""
    m = len(p_values)
    if m == 0:
        return []
    order = np.argsort(p_values)
    adj = np.empty(m, dtype=np.float64)
    prev_max = 0.0
    for rank, idx in enumerate(order):
        val = min(1.0, float(p_values[idx]) * (m - rank))
        val = max(prev_max, val)
        prev_max = val
        adj[idx] = val
    return [float(x) for x in adj]


def worst_cluster_performance(y_true: np.ndarray, y_pred: np.ndarray, cluster_ids: np.ndarray) -> dict:
    """Compute per-cluster positive recall / benign FPR distribution (disclosing worst-cluster tails)."""
    uniq = np.unique(cluster_ids)
    pos_recalls, ben_fprs = [], []
    for cid in uniq:
        mask = cluster_ids == cid
        yt, yp = y_true[mask], y_pred[mask]
        if (yt == 1).sum() >= 5:
            pos_recalls.append(float(np.mean(yp[yt == 1] == 1)))
        if (yt == 0).sum() >= 5:
            ben_fprs.append(float(np.mean(yp[yt == 0] == 1)))
    return {
        "n_eval_pos_clusters_ge5": len(pos_recalls),
        "n_eval_ben_clusters_ge5": len(ben_fprs),
        "worst_cluster_recall": round(min(pos_recalls), 4) if pos_recalls else None,
        "median_cluster_recall": round(float(np.median(pos_recalls)), 4) if pos_recalls else None,
        "worst_cluster_fpr": round(max(ben_fprs), 4) if ben_fprs else None,
        "median_cluster_fpr": round(float(np.median(ben_fprs)), 4) if ben_fprs else None,
    }


def paired_cluster_wilcoxon(
    y_true: np.ndarray,
    pred_a: np.ndarray,
    pred_b: np.ndarray,
    cluster_ids: np.ndarray,
) -> dict:
    """Paired two-sided Wilcoxon signed-rank test on per-cluster binary accuracy."""
    uniq = np.unique(cluster_ids)
    acc_a, acc_b = [], []
    for cid in uniq:
        m = cluster_ids == cid
        acc_a.append(float(np.mean(pred_a[m] == y_true[m])))
        acc_b.append(float(np.mean(pred_b[m] == y_true[m])))
    diff = np.array(acc_a) - np.array(acc_b)
    if np.allclose(diff, 0.0):
        return {"wilcoxon_stat": 0.0, "p_value": 1.0, "n_clusters": int(len(uniq))}
    res = stats.wilcoxon(acc_a, acc_b, zero_method="wilcox")
    return {"wilcoxon_stat": float(res.statistic), "p_value": float(res.pvalue), "n_clusters": int(len(uniq))}


def paired_cluster_wilcoxon_split(
    y_true: np.ndarray,
    pred_a: np.ndarray,
    pred_b: np.ndarray,
    cluster_ids: np.ndarray,
) -> dict:
    """Separately test per-benign-IP FPR and per-attack-IP Recall so abundant benign IPs never mask attacker sample size."""
    uniq = np.unique(cluster_ids)
    ben_a, ben_b = [], []
    att_a, att_b = [], []
    for cid in uniq:
        m = cluster_ids == cid
        yt = y_true[m]
        pa, pb = pred_a[m], pred_b[m]
        if (yt == 0).sum() >= 5:
            ben_a.append(float(np.mean(pa[yt == 0] == 1)))
            ben_b.append(float(np.mean(pb[yt == 0] == 1)))
        if (yt == 1).sum() >= 5:
            att_a.append(float(np.mean(pa[yt == 1] == 1)))
            att_b.append(float(np.mean(pb[yt == 1] == 1)))

    def _wtest(va, vb):
        if len(va) < 5:
            return {"n_clusters": len(va), "wilcoxon_stat": None, "p_value": None}
        diff = np.array(va) - np.array(vb)
        if np.allclose(diff, 0.0):
            return {"n_clusters": len(va), "wilcoxon_stat": 0.0, "p_value": 1.0}
        r = stats.wilcoxon(va, vb, zero_method="wilcox")
        return {"n_clusters": len(va), "wilcoxon_stat": float(r.statistic), "p_value": float(r.pvalue)}

    return {
        "benign_ip_fpr": _wtest(ben_a, ben_b),
        "attack_ip_recall": _wtest(att_a, att_b),
    }
