"""Evaluation metrics, all-positive baselines, threshold optimization, and prior-shift calibration."""

import numpy as np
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
    """Compute binary classification, chance-corrected, and ranking metrics."""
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

    return {
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "precision": float(precision_score(y_true, y_pred, zero_division=0)),
        "recall": float(recall_score(y_true, y_pred, zero_division=0)),
        "f1": float(f1_score(y_true, y_pred, zero_division=0)),
        "mcc": float(matthews_corrcoef(y_true, y_pred)),
        "balanced_accuracy": float(balanced_accuracy_score(y_true, y_pred)),
        "ppr": float(np.mean(y_pred)),
        "roc_auc": roc_auc,
        "pr_auc": pr_auc,
        "roc_auc_raw_score": roc_raw,
        "prevalence": float(np.mean(y_true)),
        "confusion_matrix": {
            "tn": int(tn),
            "fp": int(fp),
            "fn": int(fn),
            "tp": int(tp),
            "matrix": [[int(tn), int(fp)], [int(fn), int(tp)]],
        },
    }


def all_positive_reference(y_true: np.ndarray) -> dict:
    """Compute closed-form metrics of a trivial all-positive classifier for prevalence pi."""
    pi = float(np.mean(y_true))
    return {
        "prevalence": pi,
        "f1": float((2.0 * pi) / (1.0 + pi)) if pi > 0 else 0.0,
        "mcc": 0.0,
        "balanced_accuracy": 0.5,
        "roc_auc": 0.5,
        "pr_auc": pi,
        "ppr": 1.0,
        "precision": pi,
        "recall": 1.0,
    }


def exact_threshold_search(y_true: np.ndarray, scores: np.ndarray) -> dict:
    """Scan all distinct score thresholds in O(N log N) for F1-optimal and MCC-optimal points."""
    order = np.argsort(-scores)
    y_s = y_true[order]
    scores_s = scores[order]

    total_p = int(np.sum(y_true == 1))
    total_n = int(len(y_true) - total_p)

    tp_cum = np.cumsum(y_s == 1)
    fp_cum = np.cumsum(y_s == 0)

    distinct = np.where(scores_s[:-1] != scores_s[1:])[0]
    idx = np.concatenate([distinct, [len(scores_s) - 1]])

    tp = np.concatenate([[0], tp_cum[idx]])
    fp = np.concatenate([[0], fp_cum[idx]])
    fn = total_p - tp
    tn = total_n - fp
    th = np.concatenate([[scores_s[0] + 1e-9], scores_s[idx]])

    denom = 2 * tp + fp + fn
    f1 = np.where(denom > 0, 2 * tp / denom, 0.0)

    mcc_den = np.sqrt((tp + fp).astype(float) * (tp + fn) * (tn + fp) * (tn + fn))
    mcc_num = (tp.astype(float) * tn.astype(float)) - (fp.astype(float) * fn.astype(float))
    mcc = np.where(mcc_den > 0, mcc_num / mcc_den, 0.0)

    tpr = np.where(total_p > 0, tp / total_p, 0.0)
    tnr = np.where(total_n > 0, tn / total_n, 0.0)
    ba = 0.5 * (tpr + tnr)
    ppr = (tp + fp) / len(y_true)
    prec = np.where((tp + fp) > 0, tp / (tp + fp), 0.0)

    i_f1 = int(np.argmax(f1))
    i_mcc = int(np.argmax(mcc))

    def _pack(i: int) -> dict:
        return {
            "th": float(th[i]),
            "f1": float(f1[i]),
            "mcc": float(mcc[i]),
            "ba": float(ba[i]),
            "ppr": float(ppr[i]),
            "precision": float(prec[i]),
            "recall": float(tpr[i]),
        }

    return {"best_f1": _pack(i_f1), "best_mcc": _pack(i_mcc)}


def eval_at_threshold(y_true: np.ndarray, scores: np.ndarray, threshold: float) -> dict:
    """Evaluate classification metrics at a specific probability/score threshold."""
    preds = (scores >= threshold).astype(int)
    return {
        "th": float(threshold),
        "f1": float(f1_score(y_true, preds, zero_division=0)),
        "mcc": float(matthews_corrcoef(y_true, preds)),
        "ba": float(balanced_accuracy_score(y_true, preds)),
        "ppr": float(np.mean(preds)),
        "precision": float(precision_score(y_true, preds, zero_division=0)),
        "recall": float(recall_score(y_true, preds, zero_division=0)),
    }


def bayesian_prevalence_adjust(
    probs: np.ndarray,
    pi_source: float,
    pi_target: float,
    eps: float = 1e-12,
) -> np.ndarray:
    """Apply Saerens et al. (2002) prior-shift odds adjustment."""
    p = np.clip(probs, eps, 1.0 - eps)
    pi_s = np.clip(pi_source, eps, 1.0 - eps)
    pi_t = np.clip(pi_target, eps, 1.0 - eps)

    odds = p / (1.0 - p)
    rho = (pi_t / (1.0 - pi_t)) * ((1.0 - pi_s) / pi_s)
    adj_odds = odds * rho
    return adj_odds / (1.0 + adj_odds)
