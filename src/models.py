"""Unified V4 model suite across all 9 model families with locked configurations."""

from concurrent.futures import ProcessPoolExecutor
import os
import time
from catboost import CatBoostClassifier
import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score, log_loss
from sklearn.neural_network import MLPClassifier
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, TensorDataset
from xgboost import XGBClassifier

# 10 independent seeds
SEEDS = [42, 7, 13, 99, 2024, 101, 202, 303, 404, 505]

MODELS = [
    "random_forest",
    "xgboost",
    "lightgbm",
    "catboost",
    "svm",
    "isolation_forest",
    "mlp",
    "autoencoder",
    "ft_transformer",
]

MODEL_LABELS = {
    "random_forest": "Random Forest",
    "xgboost": "XGBoost",
    "lightgbm": "LightGBM",
    "catboost": "CatBoost",
    "svm": "SVM (RBF+Platt)",
    "isolation_forest": "Isolation Forest",
    "mlp": "MLP",
    "autoencoder": "Autoencoder (Benign)",
    "ft_transformer": "FT-Transformer",
}

# Only RBF-SVC dual solver + L-BFGS Platt is strictly deterministic on fixed train/val matrices.
# GBDTs (XGBoost, LightGBM, CatBoost) use subsampling/column-sampling for genuine 10-seed variation.
DETERMINISTIC_MODELS = {"svm"}


def needs_scaling(model_name: str) -> bool:
    return model_name in ("svm", "mlp", "autoencoder", "ft_transformer")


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


class BenignAutoencoder(nn.Module):
    """Lightweight benign-traffic reconstruction Autoencoder."""

    def __init__(self, in_dim: int, hidden_dim: int = 16, latent_dim: int = 4):
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(in_dim, hidden_dim),
            nn.ReLU(),
            nn.Linear(hidden_dim, latent_dim),
            nn.ReLU(),
            nn.Linear(latent_dim, hidden_dim),
            nn.ReLU(),
            nn.Linear(hidden_dim, in_dim),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.net(x)

    def reconstruction_score(self, X: np.ndarray, batch_size: int = 4096) -> np.ndarray:
        self.eval()
        scores = []
        with torch.no_grad():
            for i in range(0, len(X), batch_size):
                xb = torch.tensor(X[i : i + batch_size], dtype=torch.float32)
                recon = self.net(xb)
                mse = torch.mean((recon - xb) ** 2, dim=1)
                scores.append(torch.log1p(mse).cpu().numpy())
        return np.concatenate(scores) if scores else np.array([], dtype=np.float64)


class TabularFTTransformer(nn.Module):
    """Lightweight Feature-Tokenizer Transformer for tabular flow classification."""

    def __init__(self, n_features: int, d_token: int = 24, n_heads: int = 4, n_layers: int = 2, dropout: float = 0.1):
        super().__init__()
        self.w = nn.Parameter(torch.randn(n_features, d_token) * 0.05)
        self.b = nn.Parameter(torch.zeros(n_features, d_token))
        self.cls = nn.Parameter(torch.randn(1, 1, d_token) * 0.05)
        enc_layer = nn.TransformerEncoderLayer(
            d_model=d_token, nhead=n_heads, dim_feedforward=d_token * 2,
            dropout=dropout, batch_first=True, norm_first=True,
        )
        self.encoder = nn.TransformerEncoder(enc_layer, num_layers=n_layers, enable_nested_tensor=False)
        self.head = nn.Sequential(nn.LayerNorm(d_token), nn.Linear(d_token, 1))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        tok = x.unsqueeze(-1) * self.w.unsqueeze(0) + self.b.unsqueeze(0)
        cls_tok = self.cls.expand(x.size(0), -1, -1)
        h = self.encoder(torch.cat([cls_tok, tok], dim=1))[:, 0, :]
        return self.head(h).squeeze(-1)

    def predict_proba_positive(self, X: np.ndarray, batch_size: int = 4096) -> np.ndarray:
        self.eval()
        probs = []
        with torch.no_grad():
            for i in range(0, len(X), batch_size):
                xb = torch.tensor(X[i : i + batch_size], dtype=torch.float32)
                logits = self.forward(xb)
                probs.append(torch.sigmoid(logits).cpu().numpy())
        return np.concatenate(probs) if probs else np.array([], dtype=np.float64)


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
    X_train = np.asarray(X_train, dtype=np.float64)
    X_val = np.asarray(X_val, dtype=np.float64)
    y_train = np.asarray(y_train, dtype=int)
    y_val = np.asarray(y_val, dtype=int)

    if model_name == "random_forest":
        clf = RandomForestClassifier(n_estimators=100, class_weight="balanced", random_state=seed, n_jobs=-1)
        clf.fit(X_train, y_train)
    elif model_name == "xgboost":
        clf = XGBClassifier(
            n_estimators=150, max_depth=5, learning_rate=0.1,
            subsample=0.85, colsample_bytree=0.85,
            objective="binary:logistic", eval_metric="logloss",
            random_state=seed, n_jobs=-1,
        )
        clf.fit(X_train, y_train)
    elif model_name == "lightgbm":
        clf = lgb.LGBMClassifier(
            n_estimators=200, max_depth=6, learning_rate=0.05,
            subsample=0.85, subsample_freq=1, colsample_bytree=0.85,
            class_weight="balanced", random_state=seed, n_jobs=-1, verbose=-1,
        )
        clf.fit(X_train, y_train)
    elif model_name == "catboost":
        clf = CatBoostClassifier(
            iterations=300, depth=6, learning_rate=0.05, rsm=0.85,
            auto_class_weights="Balanced", random_seed=seed, verbose=0,
            allow_writing_files=False, thread_count=-1,
        )
        clf.fit(X_train, y_train)
    elif model_name == "svm":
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
            for th in np.linspace(raw_va.min(), raw_va.max(), 200):
                f1 = f1_score(y_val, (raw_va >= th).astype(int), zero_division=0)
                if f1 > best_f1:
                    best_f1 = f1
                    best_th = float(th)
            clf._IF_THRESHOLD = best_th
    elif model_name == "mlp":
        clf = MLPClassifier(hidden_layer_sizes=(100,), max_iter=200, early_stopping=True, random_state=seed)
        clf.fit(X_train, y_train)
    elif model_name == "autoencoder":
        torch.manual_seed(seed)
        np.random.seed(seed)
        X_ben = X_train[y_train == 0]
        if len(X_ben) < 32:
            X_ben = X_train
        ae = BenignAutoencoder(X_train.shape[1], hidden_dim=16, latent_dim=4)
        opt = torch.optim.Adam(ae.parameters(), lr=1e-3)
        loss_fn = nn.MSELoss()
        dl = DataLoader(TensorDataset(torch.tensor(X_ben, dtype=torch.float32)), batch_size=512, shuffle=True)
        ae.train()
        for _ in range(20):
            for (xb,) in dl:
                opt.zero_grad()
                loss_fn(ae(xb), xb).backward()
                opt.step()
        # Score = log1p(MSE); higher = more anomalous; pick threshold via validation F1 grid over [q05, q99]
        raw_va = ae.reconstruction_score(X_val)
        q_lo, q_hi = float(np.quantile(raw_va, 0.05)), float(np.quantile(raw_va, 0.99))
        best_th, best_f1 = float(np.quantile(raw_va, 0.90)), -1.0
        if q_hi > q_lo:
            for th in np.linspace(q_lo, q_hi, 200):
                f1 = f1_score(y_val, (raw_va >= th).astype(int), zero_division=0)
                if f1 > best_f1:
                    best_f1 = f1
                    best_th = float(th)
        ae._AE_THRESHOLD = best_th
        ae._AE_SCALE = 1.0 / max(float(np.std(raw_va)), 1e-3)
        clf = ae
    elif model_name == "ft_transformer":
        torch.manual_seed(seed)
        np.random.seed(seed)
        ft = TabularFTTransformer(X_train.shape[1], d_token=24, n_heads=4, n_layers=2, dropout=0.1)
        pos_cnt = max(1, int(np.sum(y_train == 1)))
        neg_cnt = max(1, int(np.sum(y_train == 0)))
        pos_w = torch.tensor([neg_cnt / pos_cnt], dtype=torch.float32)
        loss_fn = nn.BCEWithLogitsLoss(pos_weight=pos_w)
        opt = torch.optim.AdamW(ft.parameters(), lr=2e-3, weight_decay=1e-4)
        dl = DataLoader(
            TensorDataset(torch.tensor(X_train, dtype=torch.float32), torch.tensor(y_train, dtype=torch.float32)),
            batch_size=512, shuffle=True,
        )
        best_state = None
        best_vloss = float("inf")
        patience, wait = 4, 0
        for _ in range(15):
            ft.train()
            for xb, yb in dl:
                opt.zero_grad()
                loss_fn(ft(xb), yb).backward()
                opt.step()
            p_va = np.clip(ft.predict_proba_positive(X_val), 1e-6, 1.0 - 1e-6)
            vloss = float(log_loss(y_val, p_va, labels=[0, 1]))
            if vloss < best_vloss - 1e-4:
                best_vloss = vloss
                best_state = {k: v.clone() for k, v in ft.state_dict().items()}
                wait = 0
            else:
                wait += 1
                if wait >= patience:
                    break
        if best_state is not None:
            ft.load_state_dict(best_state)
        clf = ft
    else:
        raise ValueError(f"Unknown model: {model_name}")
    return clf, time.time() - t0


def predict_unified(model, model_name: str, X: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return (y_pred, y_prob, raw_score) under unified decision rules."""
    X = np.asarray(X, dtype=np.float64)
    if model_name in ("random_forest", "xgboost", "lightgbm", "catboost", "mlp"):
        probs = model.predict_proba(X)[:, 1]
        return (probs >= 0.5).astype(int), probs, probs
    if model_name == "svm":
        raw = _parallel_svc_decision(model, X)
        probs = model._PLATT_CAL.predict_proba(raw.reshape(-1, 1))[:, 1]
        return (probs >= 0.5).astype(int), probs, raw
    if model_name == "isolation_forest":
        raw = model.decision_function(X) * getattr(model, "_IF_ORIENTATION", -1)
        probs = 1.0 / (1.0 + np.exp(-np.clip(raw - getattr(model, "_IF_THRESHOLD", 0.0), -30, 30)))
        return (probs >= 0.5).astype(int), probs, raw
    if model_name == "autoencoder":
        raw = model.reconstruction_score(X)
        th = getattr(model, "_AE_THRESHOLD", 0.0)
        sc = getattr(model, "_AE_SCALE", 1.0)
        probs = 1.0 / (1.0 + np.exp(-np.clip((raw - th) * sc, -30, 30)))
        return (raw >= th).astype(int), probs, raw
    if model_name == "ft_transformer":
        probs = model.predict_proba_positive(X)
        return (probs >= 0.5).astype(int), probs, probs
    raise ValueError(f"Unknown model: {model_name}")
