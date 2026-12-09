"""Unified Q1 model suite across all 7 model families with consistent configurations."""

from concurrent.futures import ProcessPoolExecutor
import os
import time
from catboost import CatBoostClassifier
import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score
from sklearn.neural_network import MLPClassifier
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC
from xgboost import XGBClassifier

SEEDS = [42, 7, 13, 99, 2024]

MODELS = [
    "random_forest",
    "xgboost",
    "lightgbm",
    "catboost",
    "svm",
    "isolation_forest",
    "mlp",
]

MODEL_LABELS = {
    "random_forest": "Random Forest",
    "xgboost": "XGBoost",
    "lightgbm": "LightGBM",
    "catboost": "CatBoost",
    "svm": "SVM (RBF)",
    "isolation_forest": "Isolation Forest",
    "mlp": "MLP",
}

DETERMINISTIC_MODELS = {"xgboost", "lightgbm", "svm"}


def needs_scaling(model_name: str) -> bool:
    return model_name in ("svm", "mlp")


def scale_features(
    X_train: pd.DataFrame | np.ndarray,
    X_val: pd.DataFrame | np.ndarray,
    X_test: pd.DataFrame | np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, StandardScaler]:
    scaler = StandardScaler()
    Xtr = scaler.fit_transform(np.asarray(X_train, dtype=np.float64))
    Xva = scaler.transform(np.asarray(X_val, dtype=np.float64))
    Xte = scaler.transform(np.asarray(X_test, dtype=np.float64))
    return Xtr, Xva, Xte, scaler


def _svc_predict_chunk(args):
    model, X_chunk = args
    return model.decision_function(X_chunk)


def _parallel_svc_decision(model: SVC, X: np.ndarray, chunk_threshold: int = 30000) -> np.ndarray:
    if len(X) < chunk_threshold:
        return model.decision_function(X)
    n_workers = min(8, os.cpu_count() or 4)
    chunks = np.array_split(X, n_workers)
    with ProcessPoolExecutor(max_workers=n_workers) as ex:
        parts = list(ex.map(_svc_predict_chunk, [(model, c) for c in chunks]))
    return np.concatenate(parts)


def fit_unified_model(
    model_name: str,
    X_train: np.ndarray,
    y_train: np.ndarray,
    X_val: np.ndarray,
    y_val: np.ndarray,
    seed: int,
    if_threshold_mode: str = "val_best",
) -> tuple[object, float]:
    """Fit one unified, locked model configuration across all benchmark tables."""
    t0 = time.time()
    if model_name == "random_forest":
        clf = RandomForestClassifier(n_estimators=100, class_weight="balanced", random_state=seed, n_jobs=-1)
        clf.fit(X_train, y_train)
    elif model_name == "xgboost":
        clf = XGBClassifier(
            max_depth=5, learning_rate=0.1, objective="binary:logistic",
            eval_metric="logloss", random_state=seed, n_jobs=-1,
        )
        clf.fit(X_train, y_train)
    elif model_name == "lightgbm":
        clf = lgb.LGBMClassifier(
            n_estimators=200, max_depth=6, learning_rate=0.05,
            class_weight="balanced", random_state=seed, n_jobs=-1, verbose=-1,
        )
        clf.fit(X_train, y_train)
    elif model_name == "catboost":
        clf = CatBoostClassifier(
            iterations=300, depth=6, learning_rate=0.05,
            auto_class_weights="Balanced", random_seed=seed, verbose=0, thread_count=-1,
        )
        clf.fit(X_train, y_train)
    elif model_name == "svm":
        # Single-fit RBF SVC calibrated cleanly via validation LogisticRegression (eliminates LIBSVM CV flip)
        svc = SVC(C=1.0, kernel="rbf", probability=False, random_state=seed)
        svc.fit(X_train, y_train)
        val_raw = svc.decision_function(X_val).reshape(-1, 1)
        platt = LogisticRegression(solver="lbfgs", C=1.0)
        platt.fit(val_raw, y_val)
        svc._PLATT_CAL = platt
        clf = svc
    elif model_name == "isolation_forest":
        clf = IsolationForest(n_estimators=100, contamination=0.1, random_state=seed, n_jobs=-1)
        clf.fit(X_train)
        raw_tr = clf.decision_function(X_train)
        mean_b = raw_tr[y_train == 0].mean() if (y_train == 0).sum() > 0 else 0.0
        mean_r = raw_tr[y_train == 1].mean() if (y_train == 1).sum() > 0 else 0.0
        orient = 1 if mean_r > mean_b else -1
        clf._IF_ORIENTATION = orient
        if if_threshold_mode == "zero":
            clf._IF_THRESHOLD = 0.0
        else:
            raw_va = clf.decision_function(X_val) * orient
            best_th, best_f1 = 0.0, -1.0
            for th in np.linspace(raw_va.min(), raw_va.max(), 100):
                f1 = f1_score(y_val, (raw_va >= th).astype(int), zero_division=0)
                if f1 > best_f1:
                    best_f1 = f1
                    best_th = float(th)
            clf._IF_THRESHOLD = best_th
    elif model_name == "mlp":
        clf = MLPClassifier(
            hidden_layer_sizes=(100,), max_iter=200, early_stopping=True, random_state=seed
        )
        clf.fit(X_train, y_train)
    else:
        raise ValueError(f"Unknown model: {model_name}")
    return clf, time.time() - t0


def predict_unified(model, model_name: str, X: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return (y_pred, y_prob, raw_score) under unified decision rules."""
    if model_name in ("random_forest", "xgboost", "lightgbm", "catboost", "mlp"):
        probs = model.predict_proba(X)[:, 1]
        return (probs >= 0.5).astype(int), probs, probs
    if model_name == "svm":
        raw = _parallel_svc_decision(model, X)
        probs = model._PLATT_CAL.predict_proba(raw.reshape(-1, 1))[:, 1]
        return (probs >= 0.5).astype(int), probs, raw
    if model_name == "isolation_forest":
        raw = model.decision_function(X) * getattr(model, "_IF_ORIENTATION", -1)
        probs = 1.0 / (1.0 + np.exp(-(raw - getattr(model, "_IF_THRESHOLD", 0.0))))
        return (probs >= 0.5).astype(int), probs, raw
    raise ValueError(f"Unknown model: {model_name}")
