"""8-method strictly inductive domain adaptation framework (target_adapt vs held-out target_eval).

Zero target labels are ever read by any unsupervised adaptor or scaler.
"""

from __future__ import annotations

import numpy as np
import torch
import torch.nn as nn
from sklearn.metrics import log_loss
from sklearn.preprocessing import QuantileTransformer, RobustScaler, StandardScaler
from torch.utils.data import DataLoader, TensorDataset

from .features import align_unlabeled_coral
from .models import fit_unified_model, needs_scaling, predict_unified


class _GRL(torch.autograd.Function):
    @staticmethod
    def forward(ctx, x: torch.Tensor, alpha: float) -> torch.Tensor:
        ctx.alpha = alpha
        return x.view_as(x)

    @staticmethod
    def backward(ctx, grad_output: torch.Tensor):
        return -ctx.alpha * grad_output, None


class _DANNNet(nn.Module):
    """Domain-Adversarial Neural Network (Ganin et al., 2016) for tabular flow adaptation."""

    def __init__(self, in_dim: int, hidden: int = 64, emb_dim: int = 32):
        super().__init__()
        self.encoder = nn.Sequential(
            nn.Linear(in_dim, hidden),
            nn.ReLU(),
            nn.Dropout(0.1),
            nn.Linear(hidden, emb_dim),
            nn.ReLU(),
        )
        self.label_head = nn.Linear(emb_dim, 1)
        self.domain_head = nn.Sequential(
            nn.Linear(emb_dim, 16),
            nn.ReLU(),
            nn.Linear(16, 1),
        )

    def forward(self, x: torch.Tensor, alpha: float = 0.0):
        feat = self.encoder(x)
        y_logit = self.label_head(feat).squeeze(-1)
        d_logit = self.domain_head(_GRL.apply(feat, alpha)).squeeze(-1)
        return y_logit, d_logit

    def predict_proba_positive(self, X: np.ndarray, batch_size: int = 4096) -> np.ndarray:
        self.eval()
        out = []
        with torch.no_grad():
            for i in range(0, len(X), batch_size):
                xb = torch.tensor(X[i : i + batch_size], dtype=torch.float32)
                logits, _ = self.forward(xb, alpha=0.0)
                out.append(torch.sigmoid(logits).cpu().numpy())
        return np.concatenate(out)


def fit_and_predict_dann(
    X_tr: np.ndarray,
    y_tr: np.ndarray,
    X_va: np.ndarray,
    y_va: np.ndarray,
    X_t_adapt: np.ndarray,
    X_t_eval: np.ndarray,
    seed: int = 42,
    epochs: int = 18,
    max_lambda: float = 0.5,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Train DANN on labeled source + unlabeled target_adapt, evaluate on held-out target_eval."""
    torch.manual_seed(seed)
    np.random.seed(seed)

    sc_s = StandardScaler()
    Xs = sc_s.fit_transform(np.asarray(X_tr, dtype=np.float64))
    Xv = sc_s.transform(np.asarray(X_va, dtype=np.float64))

    sc_t = StandardScaler()
    Xta = sc_t.fit_transform(np.asarray(X_t_adapt, dtype=np.float64))
    Xte = sc_t.transform(np.asarray(X_t_eval, dtype=np.float64))

    model = _DANNNet(Xs.shape[1])
    pos_c = max(1, int(np.sum(y_tr == 1)))
    neg_c = max(1, int(np.sum(y_tr == 0)))
    cls_loss_fn = nn.BCEWithLogitsLoss(pos_weight=torch.tensor([neg_c / pos_c], dtype=torch.float32))
    dom_loss_fn = nn.BCEWithLogitsLoss()
    opt = torch.optim.AdamW(model.parameters(), lr=2e-3, weight_decay=1e-4)

    n_b = max(1, len(Xs) // 512)
    rng = np.random.default_rng(seed)
    best_state = None
    best_vloss = float("inf")

    ds_s = DataLoader(
        TensorDataset(torch.tensor(Xs, dtype=torch.float32), torch.tensor(y_tr, dtype=torch.float32)),
        batch_size=512, shuffle=True,
    )
    for ep in range(epochs):
        model.train()
        p = ep / max(1, epochs - 1)
        alpha = max_lambda * (2.0 / (1.0 + np.exp(-10.0 * p)) - 1.0)
        for xs_b, ys_b in ds_s:
            t_idx = rng.choice(len(Xta), size=len(xs_b), replace=len(Xta) < len(xs_b))
            xt_b = torch.tensor(Xta[t_idx], dtype=torch.float32)

            x_all = torch.cat([xs_b, xt_b], dim=0)
            y_logits, d_logits = model(x_all, alpha=alpha)
            loss_cls = cls_loss_fn(y_logits[: len(xs_b)], ys_b)
            d_labels = torch.cat([torch.zeros(len(xs_b)), torch.ones(len(xt_b))])
            loss_dom = dom_loss_fn(d_logits, d_labels)
            loss = loss_cls + 0.5 * loss_dom

            opt.zero_grad()
            loss.backward()
            opt.step()

        p_va = np.clip(model.predict_proba_positive(Xv), 1e-6, 1.0 - 1e-6)
        vloss = float(log_loss(y_va, p_va, labels=[0, 1]))
        if vloss < best_vloss:
            best_vloss = vloss
            best_state = {k: v.clone() for k, v in model.state_dict().items()}

    if best_state is not None:
        model.load_state_dict(best_state)
    probs_va = model.predict_proba_positive(Xv)
    probs_adapt = model.predict_proba_positive(Xta)
    probs = model.predict_proba_positive(Xte)
    return (probs >= 0.5).astype(int), probs, probs, probs_va, (probs_va >= 0.5).astype(int), probs_adapt


def sinkhorn_barycentric_transport(
    X_source: np.ndarray,
    X_val: np.ndarray,
    X_target_adapt: np.ndarray,
    X_target_eval: np.ndarray,
    reg: float = 0.15,
    n_anchors: int = 1500,
    seed: int = 42,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Log-stabilized Entropic Optimal Transport (Sinkhorn-Knopp) barycentric mapping into target domain.

    Fits strictly between scaled source X_source and unlabeled target_adapt; transforms target_eval
    solely via target_adapt scaler (no transductive test leakage!).
    """
    rng = np.random.default_rng(seed)
    sc_s = StandardScaler()
    Xs = sc_s.fit_transform(np.asarray(X_source, dtype=np.float64))
    Xv = sc_s.transform(np.asarray(X_val, dtype=np.float64))

    sc_t = StandardScaler()
    Xta_all = sc_t.fit_transform(np.asarray(X_target_adapt, dtype=np.float64))
    Xte = sc_t.transform(np.asarray(X_target_eval, dtype=np.float64))

    idx_a = rng.choice(len(Xta_all), size=min(len(Xta_all), n_anchors), replace=False)
    Xt_anc = Xta_all[idx_a]

    def _transport_batch(X_in: np.ndarray) -> np.ndarray:
        out_parts = []
        batch = 1500
        m = len(Xt_anc)
        log_b = -np.log(m)
        for i in range(0, len(X_in), batch):
            xb = X_in[i : i + batch]
            n = len(xb)
            C = np.sum((xb[:, None, :] - Xt_anc[None, :, :]) ** 2, axis=2)
            med = float(np.median(C))
            C = C / max(med, 1e-4)
            K = -C / reg
            log_a = -np.log(n)
            u = np.zeros(n)
            v = np.zeros(m)
            for _ in range(35):
                # Stabilized log-sum-exp updates
                M_u = K + v[None, :]
                m_u = np.max(M_u, axis=1, keepdims=True)
                u = log_a - (m_u[:, 0] + np.log(np.sum(np.exp(M_u - m_u), axis=1) + 1e-30))

                M_v = K + u[:, None]
                m_v = np.max(M_v, axis=0, keepdims=True)
                v = log_b - (m_v[0, :] + np.log(np.sum(np.exp(M_v - m_v), axis=0) + 1e-30))

            log_P = K + u[:, None] + v[None, :]
            # Row-normalize barycentric conditional expectation
            row_max = np.max(log_P, axis=1, keepdims=True)
            W = np.exp(log_P - row_max)
            W /= np.sum(W, axis=1, keepdims=True) + 1e-12
            out_parts.append(W @ Xt_anc)
        return np.vstack(out_parts)

    Xs_ot = _transport_batch(Xs)
    Xv_ot = _transport_batch(Xv)
    return Xs_ot, Xv_ot, Xte


def run_inductive_adaptor(
    method: str,
    model_name: str,
    X_tr: np.ndarray,
    y_tr: np.ndarray,
    X_va: np.ndarray,
    y_va: np.ndarray,
    X_t_adapt: np.ndarray,
    X_t_eval: np.ndarray,
    seed: int = 42,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Run any of {none, standard, robust, quantile, coral, dann, sinkhorn_ot} strictly inductively.

    Returns (y_pred_eval, y_prob_eval, raw_eval, y_prob_val, y_pred_val).
    """
    if method == "dann":
        return fit_and_predict_dann(X_tr, y_tr, X_va, y_va, X_t_adapt, X_t_eval, seed=seed)

    if method == "none":
        if needs_scaling(model_name):
            sc = StandardScaler()
            Xs, Xv, Xta_s, Xte = sc.fit_transform(X_tr), sc.transform(X_va), sc.transform(X_t_adapt), sc.transform(X_t_eval)
        else:
            Xs, Xv, Xta_s, Xte = X_tr, X_va, X_t_adapt, X_t_eval
    elif method == "standard":
        sc = StandardScaler()
        Xs, Xv, Xta_s, Xte = sc.fit_transform(X_tr), sc.transform(X_va), sc.transform(X_t_adapt), sc.transform(X_t_eval)
    elif method == "robust":
        sc = RobustScaler()
        Xs, Xv, Xta_s, Xte = sc.fit_transform(X_tr), sc.transform(X_va), sc.transform(X_t_adapt), sc.transform(X_t_eval)
    elif method == "quantile":
        qt_s = QuantileTransformer(n_quantiles=min(1000, len(X_tr)), output_distribution="normal", random_state=seed)
        qt_t = QuantileTransformer(n_quantiles=min(1000, len(X_t_adapt)), output_distribution="normal", random_state=seed)
        Xs = qt_s.fit_transform(X_tr)
        Xv = qt_s.transform(X_va)
        Xta_s = qt_t.fit_transform(X_t_adapt)
        Xte = qt_t.transform(X_t_eval)
    elif method == "coral":
        sc_t = StandardScaler().fit(X_t_adapt)
        Xs, Xv, Xta_s = align_unlabeled_coral(X_tr, X_va, X_t_adapt)
        Xte = sc_t.transform(X_t_eval)
    elif method == "sinkhorn_ot":
        Xs, Xv, Xte = sinkhorn_barycentric_transport(X_tr, X_va, X_t_adapt, X_t_eval, seed=seed)
        sc_t = StandardScaler().fit(X_t_adapt)
        Xta_s = sc_t.transform(X_t_adapt)
    else:
        raise ValueError(f"Unknown adaptation method: {method}")

    clf, _ = fit_unified_model(model_name, Xs, y_tr, Xv, y_va, seed=seed)
    yv_pred, yv_prob, _ = predict_unified(clf, model_name, Xv)
    _, ya_prob, _ = predict_unified(clf, model_name, Xta_s)
    yt_pred, yt_prob, yt_raw = predict_unified(clf, model_name, Xte)
    return yt_pred, yt_prob, yt_raw, yv_prob, yv_pred, ya_prob
