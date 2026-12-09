"""Model factories, validation tuning, and standardized score extraction."""

import time
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.metrics import f1_score
from sklearn.model_selection import ParameterGrid
from sklearn.neural_network import MLPClassifier
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC
from xgboost import XGBClassifier

SEEDS = [42, 7, 13, 99, 2024]
MODELS = ["random_forest", "xgboost", "svm", "isolation_forest", "mlp"]

PRIMARY_GRID_CONFIGS = {
    "random_forest": {
        "cls": RandomForestClassifier,
        "grid": {"n_estimators": [100, 200], "max_depth": [None, 15]},
        "params_fixed": {"class_weight": "balanced", "n_jobs": -1},
        "needs_scaling": False,
    },
    "xgboost": {
        "cls": XGBClassifier,
        "grid": {"max_depth": [5, 7], "learning_rate": [0.1, 0.05]},
        "params_fixed": {"objective": "binary:logistic", "eval_metric": "logloss", "n_jobs": -1},
        "needs_scaling": False,
    },
    "svm": {
        "cls": SVC,
        "grid": {"C": [1.0, 5.0], "kernel": ["rbf"]},
        "params_fixed": {"probability": True},
        "needs_scaling": True,
    },
    "isolation_forest": {
        "cls": IsolationForest,
        "grid": {"contamination": [0.1]},
        "params_fixed": {"n_jobs": -1},
        "needs_scaling": False,
    },
    "mlp": {
        "cls": MLPClassifier,
        "grid": {"hidden_layer_sizes": [(100,), (200,)], "alpha": [1e-4]},
        "params_fixed": {"max_iter": 200},
        "needs_scaling": True,
    },
}

FIXED_MODEL_CONFIGS = {
    "random_forest": {
        "cls": RandomForestClassifier,
        "params": {"n_estimators": 100, "class_weight": "balanced", "n_jobs": -1},
        "needs_scaling": False,
    },
    "xgboost": {
        "cls": XGBClassifier,
        "params": {"max_depth": 5, "learning_rate": 0.1, "objective": "binary:logistic", "eval_metric": "logloss", "n_jobs": -1},
        "needs_scaling": False,
    },
    "svm": {
        "cls": SVC,
        "params": {"C": 1.0, "kernel": "rbf", "probability": True},
        "needs_scaling": True,
    },
    "isolation_forest": {
        "cls": IsolationForest,
        "params": {"contamination": 0.1, "n_jobs": -1},
        "needs_scaling": False,
    },
    "mlp": {
        "cls": MLPClassifier,
        "params": {"hidden_layer_sizes": (100,), "max_iter": 200},
        "needs_scaling": True,
    },
}


def scale_split_features(
    X_train: pd.DataFrame,
    X_val: pd.DataFrame,
    X_test: pd.DataFrame,
    feature_names: list[str],
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, StandardScaler]:
    """Fit StandardScaler strictly on train split and transform val/test."""
    scaler = StandardScaler()
    X_tr = pd.DataFrame(scaler.fit_transform(X_train[feature_names]), columns=feature_names, index=X_train.index)
    X_va = pd.DataFrame(scaler.transform(X_val[feature_names]), columns=feature_names, index=X_val.index)
    X_te = pd.DataFrame(scaler.transform(X_test[feature_names]), columns=feature_names, index=X_test.index)
    return X_tr, X_va, X_te, scaler


def _orient_isolation_forest(
    model: IsolationForest,
    X_train,
    y_train: np.ndarray,
    X_val,
    y_val: np.ndarray,
    if_threshold_mode: str = "val_best",
) -> None:
    """Orient Isolation Forest anomaly score using source training means and set threshold."""
    raw_train = model.decision_function(X_train)
    mean_b = raw_train[y_train == 0].mean() if (y_train == 0).sum() > 0 else 0.0
    mean_r = raw_train[y_train == 1].mean() if (y_train == 1).sum() > 0 else 0.0
    orientation = 1 if mean_r > mean_b else -1
    model._IF_ORIENTATION = orientation

    if if_threshold_mode == "zero":
        model._IF_THRESHOLD = 0.0
        return

    raw_val = model.decision_function(X_val) * orientation
    if if_threshold_mode == "val_median":
        model._IF_THRESHOLD = float(np.median(raw_val))
        return

    if if_threshold_mode == "val_best":
        best_th = 0.0
        best_f1 = -1.0
        for th in np.linspace(raw_val.min(), raw_val.max(), 100):
            f1 = f1_score(y_val, (raw_val >= th).astype(int), zero_division=0)
            if f1 > best_f1:
                best_f1 = f1
                best_th = float(th)
        model._IF_THRESHOLD = best_th
        return

    raise ValueError(f"Unknown if_threshold_mode: {if_threshold_mode}")


def predict_scores(model, model_name: str, X) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return (binary_pred, continuous_prob, raw_score) for a fitted model."""
    if model_name in ("random_forest", "xgboost", "mlp"):
        probs = model.predict_proba(X)[:, 1]
        return (probs >= 0.5).astype(int), probs, probs
    if model_name == "svm":
        probs = model.predict_proba(X)[:, 1]
        return (probs >= 0.5).astype(int), probs, model.decision_function(X)
    if model_name == "isolation_forest":
        orientation = getattr(model, "_IF_ORIENTATION", -1)
        thresh = getattr(model, "_IF_THRESHOLD", 0.0)
        raw_scores = model.decision_function(X) * orientation
        probs = 1.0 / (1.0 + np.exp(-(raw_scores - thresh)))
        return (probs >= 0.5).astype(int), probs, raw_scores
    raise ValueError(f"Unknown model: {model_name}")


def fit_tuned_model(
    model_name: str,
    X_train,
    y_train: np.ndarray,
    X_val,
    y_val: np.ndarray,
    seed: int,
    use_grid_search: bool = True,
    if_threshold_mode: str = "val_best",
    if_contamination: float | str | None = None,
) -> tuple[object, dict, float, float]:
    """Train a model (with optional validation grid search) and return (model, params, val_f1, train_sec)."""
    t0 = time.time()
    if use_grid_search:
        cfg = PRIMARY_GRID_CONFIGS[model_name]
        Cls = cfg["cls"]
        grid = list(ParameterGrid(cfg["grid"]))
        best_val_f1 = -np.inf
        best_model = None
        best_params = None

        for p in grid:
            params = dict(cfg["params_fixed"])
            params.update(p)
            params["random_state"] = seed
            if model_name == "isolation_forest" and if_contamination is not None:
                params["contamination"] = if_contamination
            model = Cls(**params)
            model.fit(X_train, y_train)
            if model_name == "isolation_forest":
                _orient_isolation_forest(model, X_train, y_train, X_val, y_val, if_threshold_mode=if_threshold_mode)
            val_pred, _, _ = predict_scores(model, model_name, X_val)
            val_f1 = float(f1_score(y_val, val_pred, zero_division=0))
            if val_f1 > best_val_f1:
                best_val_f1 = val_f1
                best_model = model
                best_params = params
        return best_model, best_params, float(best_val_f1), time.time() - t0

    cfg = FIXED_MODEL_CONFIGS[model_name]
    params = dict(cfg["params"])
    params["random_state"] = seed
    if model_name == "isolation_forest" and if_contamination is not None:
        params["contamination"] = if_contamination
    model = cfg["cls"](**params)
    if model_name == "isolation_forest":
        model.fit(X_train)
        _orient_isolation_forest(model, X_train, y_train, X_val, y_val, if_threshold_mode=if_threshold_mode)
    else:
        model.fit(X_train, y_train)
    val_pred, _, _ = predict_scores(model, model_name, X_val)
    val_f1 = float(f1_score(y_val, val_pred, zero_division=0))
    return model, params, val_f1, time.time() - t0
