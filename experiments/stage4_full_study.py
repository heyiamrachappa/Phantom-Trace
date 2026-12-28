#!/usr/bin/env python3
"""Stage 4: Full Multi-Extractor, Single-Variable Ablation, Control & Small-Label Audit.

Follows frozen protocol: configs/stage4_full_study_protocol.yaml
- 3 PCAP suites: lab1_ctu_iot23 (real), lab2_farmflow (real), lab3_synth_unseen (synthetic, held out unseen)
- 3 extractors: ext_a_zeek_ip, ext_b_cic_payload, ext_c_netflow_frame (all 9x9 combinations)
- Single-variable ablations from ext_a: byte_mode, idle_timeout_s, direction_mode, dedup_flows,
  fin_split, iat_mode, dedup_syn_retransmit
- Primary models: random_forest, xgboost, logistic_regression (5 seeds)
- Controls: within-lab, shuffled-label, majority dummy, single-feature flow_bytes threshold
- Small labeled target sample detector (k = 10, 25, 50, 100; 20 draws) vs unlabeled MMD/KS/r_w1/PSRI_PF
- Realistic low-prevalence false alerts (0.1%, 1%, 5%, 10%)
- Approved stretch-goal evaluation (Rank-ECDF CORAL & 2-GMM cutoff) tested honestly ONCE on unseen lab3.
"""

from __future__ import annotations

import io
import json
import sys
import time
import zipfile
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.dummy import DummyClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import matthews_corrcoef, roc_auc_score
from sklearn.mixture import GaussianMixture
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.adaptation import run_inductive_adaptor
from src.features import FEATURES_5_CORE
from src.metrics import compute_classification_metrics
from src.models import fit_unified_model, predict_unified
from src.pcap_extractors import ExtractorConfig, extract_flows_from_stream, flows_to_df
from src.psri import compute_psri_data_profile

OUT_PATH = ROOT / "results" / "stage4" / "stage4_full_study_results.json"
CACHE_DIR = ROOT / "data" / "mapped" / "stage4_extracted"

SEEDS = [42, 7, 13, 99, 2024]
MODELS = ["random_forest", "xgboost", "logistic_regression"]
MAX_TRAIN, MAX_VAL, MAX_TEST = 8000, 2000, 15000

EXT_A = ExtractorConfig("ext_a_zeek_ip", byte_mode="ip", iat_mode="dur_over_pkts", idle_timeout_s=30.0, active_timeout_s=120.0, fin_split=False, dedup_syn_retransmit=True, direction_mode="bidir", dedup_flows=False)
EXT_B = ExtractorConfig("ext_b_cic_payload", byte_mode="payload", iat_mode="exact", idle_timeout_s=120.0, active_timeout_s=120.0, fin_split=True, dedup_syn_retransmit=False, direction_mode="bidir", dedup_flows=False)
EXT_C = ExtractorConfig("ext_c_netflow_frame", byte_mode="frame", iat_mode="dur_over_pkts", idle_timeout_s=60.0, active_timeout_s=120.0, fin_split=False, dedup_syn_retransmit=False, direction_mode="bidir", dedup_flows=False)

EXTRACTORS = [EXT_A, EXT_B, EXT_C]

SINGLE_VAR_ABLATIONS = [
    ("byte_payload", replace(EXT_A, name="abl_byte_payload", byte_mode="payload")),
    ("byte_frame", replace(EXT_A, name="abl_byte_frame", byte_mode="frame")),
    ("idle_60s", replace(EXT_A, name="abl_idle_60s", idle_timeout_s=60.0)),
    ("idle_120s", replace(EXT_A, name="abl_idle_120s", idle_timeout_s=120.0)),
    ("dir_unidir", replace(EXT_A, name="abl_dir_unidir", direction_mode="unidir")),
    ("dedup_true", replace(EXT_A, name="abl_dedup_true", dedup_flows=True)),
    ("fin_split_true", replace(EXT_A, name="abl_fin_split_true", fin_split=True)),
    ("iat_exact", replace(EXT_A, name="abl_iat_exact", iat_mode="exact")),
    ("keep_syn_retx", replace(EXT_A, name="abl_keep_syn_retx", dedup_syn_retransmit=False)),
]


def _load_iot23_labels(conn_path: Path) -> dict[tuple, int]:
    raw_map: dict[tuple, set[int]] = {}
    with open(conn_path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            if not line or line.startswith("#"):
                continue
            parts = line.rstrip("\n").split("\t")
            if len(parts) < 21:
                continue
            tail = parts[20].split()
            if len(tail) < 2:
                continue
            if tail[1].lower() == "benign":
                y = 0
            elif len(tail) >= 3 and "portscan" in tail[2].lower():
                y = 1
            else:
                continue
            proto = 6 if parts[6] == "tcp" else (17 if parts[6] == "udp" else 0)
            if proto == 0:
                continue
            try:
                sp, dp = int(parts[3]), int(parts[5])
            except ValueError:
                continue
            a, b = (parts[2], sp), (parts[4], dp)
            key = (a, b, proto) if a <= b else (b, a, proto)
            s = raw_map.get(key)
            if s is None:
                raw_map[key] = {y}
            else:
                s.add(y)
    return {k: next(iter(v)) for k, v in raw_map.items() if len(v) == 1}


def extract_lab(lab: str, cfg: ExtractorConfig) -> pd.DataFrame:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_p = CACHE_DIR / f"{lab}__{cfg.name}.parquet"
    if cache_p.exists():
        return pd.read_parquet(cache_p)

    rows = []
    if lab == "lab1_ctu_iot23":
        for cap in ("CTU-IoT-Malware-Capture-1-1", "CTU-IoT-Malware-Capture-3-1"):
            cap_dir = ROOT / "data" / "external" / "iot23" / cap
            lmap = _load_iot23_labels(cap_dir / "conn.log.labeled")
            with open(cap_dir / "capture.pcap", "rb") as fp:
                extracted = extract_flows_from_stream(fp, cfg, label=None, capture_id=cap, max_packets=500000)
            for r in extracted:
                a, b = (r["src_ip"], r["src_port"]), (r["dst_ip"], r["dst_port"])
                key = (a, b, r["proto"]) if a <= b else (b, a, r["proto"])
                y = lmap.get(key)
                if y is not None:
                    r["label"] = y
                    rows.append(r)
    elif lab == "lab2_farmflow":
        zpath = ROOT / "data" / "external" / "farmflow" / "farm-flow.zip"
        with zipfile.ZipFile(zpath) as z:
            names = sorted(z.namelist())
            norm_p = [n for n in names if n.startswith("Captures/08_2022/Normal/") and n.endswith(".pcap")][:200]
            norm_p += [n for n in names if n.startswith("Captures/09_2022/Normal/") and n.endswith(".pcap")][:200]
            scan_p = [n for n in names if n.startswith("Captures/08_2022/Port_Scanning/") and n.endswith(".pcap")]
            scan_p += [n for n in names if n.startswith("Captures/09_2022/Port_Scanning/") and n.endswith(".pcap")]
            for lbl, plist in ((0, norm_p), (1, scan_p)):
                for pname in plist:
                    with z.open(pname) as rf:
                        buf = io.BytesIO(rf.read())
                    rows.extend(extract_flows_from_stream(buf, cfg, label=lbl, capture_id=pname))
    elif lab == "lab3_synth_unseen":
        sdir = ROOT / "data" / "synthetic" / "pcaps"
        for pf in sorted(sdir.glob("*.pcap")):
            lbl = 0 if pf.stem == "benign_traffic" else 1
            with open(pf, "rb") as fp:
                rows.extend(extract_flows_from_stream(fp, cfg, label=lbl, capture_id=pf.name))
    else:
        raise ValueError(lab)

    df = flows_to_df(rows)
    if cfg.dedup_flows and len(df):
        df = df.drop_duplicates(subset=FEATURES_5_CORE).reset_index(drop=True)
    df.to_parquet(cache_p, index=False)
    print(f"  Extracted {lab}__{cfg.name}: {len(df):,} flows (prev={df['label'].mean():.4f})")
    return df


def _split_df(df: pd.DataFrame, seed: int = 42):
    y = df["label"].to_numpy(dtype=int)
    idx = np.arange(len(df))
    counts = np.bincount(y, minlength=2)
    if len(df) < 20 or len(np.unique(y)) < 2 or counts.min() < 5:
        return df.reset_index(drop=True), df.reset_index(drop=True), df.reset_index(drop=True)
    trv, te = train_test_split(idx, test_size=0.4, stratify=y, random_state=seed)
    tr, va = train_test_split(trv, test_size=0.17, stratify=y[trv], random_state=seed)
    rng = np.random.default_rng(seed)
    cap = lambda a, m: rng.choice(a, size=m, replace=False) if len(a) > m else a
    return (
        df.iloc[cap(tr, MAX_TRAIN)].reset_index(drop=True),
        df.iloc[cap(va, MAX_VAL)].reset_index(drop=True),
        df.iloc[cap(te, MAX_TEST)].reset_index(drop=True),
    )


def _fit_predict(model: str, Xtr, ytr, Xva, yva, Xte, seed: int):
    if model == "logistic_regression":
        sc = StandardScaler()
        Xs = sc.fit_transform(Xtr)
        Xt = sc.transform(Xte)
        clf = LogisticRegression(max_iter=500, class_weight="balanced", random_state=seed).fit(Xs, ytr)
        pr = clf.predict_proba(Xt)[:, 1]
        return (pr >= 0.5).astype(int), pr, pr
    elif model == "dummy_majority":
        clf = DummyClassifier(strategy="most_frequent").fit(Xtr, ytr)
        pr = clf.predict_proba(Xte)[:, 1] if clf.predict_proba(Xte).shape[1] > 1 else np.zeros(len(Xte))
        return clf.predict(Xte), pr, pr
    elif model == "single_feat_bytes":
        # Choose direction & median threshold strictly from source train
        j = FEATURES_5_CORE.index("flow_bytes")
        auc_s = roc_auc_score(ytr, Xtr[:, j])
        sign = 1.0 if auc_s >= 0.5 else -1.0
        th = float(np.median(Xtr[:, j]))
        scores = sign * (Xte[:, j] - th)
        preds = (scores >= 0.0).astype(int)
        probs = 1.0 / (1.0 + np.exp(-np.clip(scores / (np.std(Xtr[:, j]) + 1e-6), -20, 20)))
        return preds, probs, scores
    else:
        clf, _ = fit_unified_model(model, Xtr, ytr, Xva, yva, seed=seed)
        return predict_unified(clf, model, Xte)


def _eval_transfer_cell(tr, va, te, model: str, shuffle_labels: bool = False):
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


def _transfer_level_boot(vals: list[float], n_boot: int = 2000, seed: int = 42) -> list[float]:
    arr = np.asarray(vals, dtype=np.float64)
    if len(arr) < 2:
        return [round(float(arr[0]), 4), round(float(arr[0]), 4)] if len(arr) else [None, None]
    rng = np.random.default_rng(seed)
    bs = [float(np.mean(rng.choice(arr, size=len(arr), replace=True))) for _ in range(n_boot)]
    return [round(float(np.percentile(bs, 2.5)), 4), round(float(np.percentile(bs, 97.5)), 4)]


def _low_prevalence_stats(y_true: np.ndarray, y_pred: np.ndarray, prevalences=(0.001, 0.01, 0.05, 0.10), n_draws=20, seed=42):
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
        alerts, fprs, precs, mccs = [], [], [], []
        for _ in range(n_draws):
            ip = rng.choice(pos, size=np_, replace=True)
            ineg = rng.choice(neg, size=nn_, replace=True)
            yt = np.concatenate([np.ones(np_, int), np.zeros(nn_, int)])
            yp = np.concatenate([y_pred[ip], y_pred[ineg]])
            fp = int(np.sum((yp == 1) & (yt == 0)))
            tp = int(np.sum((yp == 1) & (yt == 1)))
            alerts.append(float(np.sum(yp == 1)))
            fprs.append(fp / max(1, nn_))
            precs.append(tp / max(1, tp + fp))
            mccs.append(float(matthews_corrcoef(yt, yp)))
        out[f"prev_{pi}"] = {
            "alerts_per_10k": round(float(np.mean(alerts)), 1),
            "fpr": round(float(np.mean(fprs)), 4),
            "precision": round(float(np.mean(precs)), 4),
            "mcc": round(float(np.mean(mccs)), 4),
        }
    return out


def _rank_ecdf_stretch(X_tr, y_tr, X_va, y_va, X_te, y_te, model="random_forest", seed=42):
    """Approved Stretch Method 1: Rank-ECDF Marginal Alignment (zero target labels) + CORAL."""
    def _rank_cols(X):
        R = np.zeros_like(X, dtype=np.float64)
        for j in range(X.shape[1]):
            col = X[:, j]
            s = np.sort(col)
            R[:, j] = np.searchsorted(s, col, side="right") / max(1, len(s))
        return R

    R_tr, R_va, R_te = _rank_cols(X_tr), _rank_cols(X_va), _rank_cols(X_te)
    yp_r, ypr_r, raw_r, _, _, _ = run_inductive_adaptor("coral", model, R_tr, y_tr, R_va, y_va, R_te, R_te, seed=seed)
    m_r = compute_classification_metrics(y_te, yp_r, ypr_r, raw_score=raw_r)

    # Approved Stretch Method 2: 2-component GMM posterior cutoff on unlabeled target scores
    yp_n, ypr_n, _, _, _, _ = run_inductive_adaptor("none", model, X_tr, y_tr, X_va, y_va, X_te, X_te, seed=seed)
    p = np.asarray(ypr_n, dtype=np.float64).reshape(-1, 1)
    if np.std(p) < 1e-4:
        gmm_mcc, gmm_fpr, gmm_abs = None, None, True
    else:
        gmm = GaussianMixture(n_components=2, random_state=seed).fit(p)
        means = gmm.means_.ravel()
        hi_c = int(np.argmax(means))
        sep = abs(means[1] - means[0]) / max(1e-6, float(np.sqrt(np.mean(gmm.covariances_.ravel()))))
        if sep < 1.0:
            gmm_mcc, gmm_fpr, gmm_abs = None, None, True
        else:
            yp_g = (gmm.predict(p) == hi_c).astype(int)
            mg = compute_classification_metrics(y_te, yp_g, ypr_n)
            gmm_mcc, gmm_fpr, gmm_abs = round(mg["mcc"], 4), round(mg["fpr"], 4), False

    return {
        "rank_ecdf_coral_mcc": round(m_r["mcc"], 4),
        "rank_ecdf_coral_fpr": round(m_r["fpr"], 4),
        "rank_ecdf_coral_roc": round(m_r["roc_auc"], 4),
        "gmm2_abstained": gmm_abs,
        "gmm2_mcc": gmm_mcc,
        "gmm2_fpr": gmm_fpr,
    }


def main() -> None:
    t0 = time.time()
    labs = ["lab1_ctu_iot23", "lab2_farmflow", "lab3_synth_unseen"]
    print("=== Stage 4a: Extracting 3 suites x 3 extractors ===")
    raw_data = {}
    splits = {}
    for lab in labs:
        for cfg in EXTRACTORS:
            df = extract_lab(lab, cfg)
            raw_data[(lab, cfg.name)] = df
            splits[(lab, cfg.name)] = _split_df(df, seed=42)

    print("=== Stage 4b: Full 3x3 Lab x Extractor Transfer Matrix (3 models, 5 seeds) ===")
    matrix_rows = []
    shift_records = []
    low_prev_records = {}

    for sl in ("lab1_ctu_iot23", "lab2_farmflow"):
        for se in [c.name for c in EXTRACTORS]:
            tr, va, _ = splits[(sl, se)]
            for tl in labs:
                for te_name in [c.name for c in EXTRACTORS]:
                    _, _, te = splits[(tl, te_name)]
                    if sl == tl and se == te_name:
                        regime = "within_lab_same_ext"
                    elif sl == tl:
                        regime = "same_lab_cross_ext"
                    elif se == te_name:
                        regime = "cross_lab_same_ext"
                    else:
                        regime = "cross_lab_cross_ext"
                    psri = compute_psri_data_profile(tr, te, FEATURES_5_CORE, seed=42)
                    for m in MODELS:
                        res, (yp, ypr, yte) = _eval_transfer_cell(tr, va, te, m)
                        row = {
                            "src_lab": sl, "src_ext": se, "tgt_lab": tl, "tgt_ext": te_name,
                            "regime": regime, "model": m, **res,
                            "unseen_lab3_target": (tl == "lab3_synth_unseen" and sl != "lab3_synth_unseen"),
                            "psri_pf": psri["r_data_nor_pf"], "mmd": psri["baseline_mmd"],
                            "ks": psri["baseline_ks"], "r_w1": psri["r_w1"],
                        }
                        matrix_rows.append(row)
                        if sl != tl:
                            shift_records.append((row, yte, yp, ypr))
                        if m == "xgboost" and se == te_name and sl != tl and te_name == "ext_a_zeek_ip":
                            low_prev_records[f"{sl}->{tl}"] = _low_prevalence_stats(yte, yp)

    # Regime summary with transfer-level bootstrap CIs
    regime_summary = {}
    for reg in ("within_lab_same_ext", "same_lab_cross_ext", "cross_lab_same_ext", "cross_lab_cross_ext"):
        sub = [r for r in matrix_rows if r["regime"] == reg]
        mccs = [r["mcc"] for r in sub]
        rocs = [r["roc_auc"] for r in sub if r["roc_auc"] is not None]
        regime_summary[reg] = {
            "n_transfer_cells": len(sub),
            "mean_mcc": round(float(np.mean(mccs)), 4),
            "mcc_transfer_boot_ci95": _transfer_level_boot(mccs),
            "mean_roc_auc": round(float(np.mean(rocs)), 4) if rocs else None,
            "roc_transfer_boot_ci95": _transfer_level_boot(rocs),
        }
    print("  Regime Summary:", json.dumps(regime_summary, indent=2))

    print("=== Stage 4c: Single-Variable Extractor Ablations (vs ext_a baseline) ===")
    abl_results = {}
    for lab in ("lab1_ctu_iot23", "lab2_farmflow"):
        tr_b, va_b, te_b = splits[(lab, "ext_a_zeek_ip")]
        base_m = {}
        for m in MODELS:
            res_b, _ = _eval_transfer_cell(tr_b, va_b, te_b, m)
            base_m[m] = res_b
        abl_results[lab] = {"baseline_ext_a": base_m, "ablations": {}}
        for abl_label, cfg in SINGLE_VAR_ABLATIONS:
            df_a = extract_lab(lab, cfg)
            _, _, te_a = _split_df(df_a, seed=42)
            ar = {}
            for m in MODELS:
                res_a, _ = _eval_transfer_cell(tr_b, va_b, te_a, m)
                ar[m] = {
                    **res_a,
                    "delta_mcc_vs_ext_a": round(res_a["mcc"] - base_m[m]["mcc"], 4),
                    "delta_roc_vs_ext_a": round(res_a["roc_auc"] - base_m[m]["roc_auc"], 4) if (res_a["roc_auc"] is not None and base_m[m]["roc_auc"] is not None) else None,
                }
            abl_results[lab]["ablations"][abl_label] = ar
            print(f"  [{lab}] {abl_label:16s} XGB ΔMCC={ar['xgboost']['delta_mcc_vs_ext_a']:+.4f} RF ΔMCC={ar['random_forest']['delta_mcc_vs_ext_a']:+.4f}")

    print("=== Stage 4d: Controls (Shuffled Labels, Majority Dummy, Single-Feature Bytes) ===")
    controls = {}
    for sl, tl in [("lab1_ctu_iot23", "lab1_ctu_iot23"), ("lab1_ctu_iot23", "lab2_farmflow"), ("lab2_farmflow", "lab1_ctu_iot23")]:
        tr, va, _ = splits[(sl, "ext_a_zeek_ip")]
        _, _, te = splits[(tl, "ext_a_zeek_ip")]
        key = f"{sl}->{tl}"
        controls[key] = {
            "shuffled_xgb": _eval_transfer_cell(tr, va, te, "xgboost", shuffle_labels=True)[0],
            "shuffled_rf": _eval_transfer_cell(tr, va, te, "random_forest", shuffle_labels=True)[0],
            "dummy_majority": _eval_transfer_cell(tr, va, te, "dummy_majority")[0],
            "single_feat_bytes": _eval_transfer_cell(tr, va, te, "single_feat_bytes")[0],
        }
        print(f"  {key:32s} shuf_XGB={controls[key]['shuffled_xgb']['mcc']:+.4f} dummy={controls[key]['dummy_majority']['mcc']:+.4f} 1feat={controls[key]['single_feat_bytes']['mcc']:+.4f}")

    print("=== Stage 4e: Small Labeled Target Sample vs Unlabeled Shift Metrics ===")
    y_fail = np.array([1 if r["mcc"] < 0.20 else 0 for r, _, _, _ in shift_records], dtype=int)
    small_lbl_out = {
        "n_cross_lab_cells": len(shift_records),
        "n_failures_mcc_lt_02": int(y_fail.sum()),
        "unlabeled_aurocs": {
            "psri_pf": round(float(roc_auc_score(y_fail, [r["psri_pf"] for r, _, _, _ in shift_records])), 4) if 0 < y_fail.sum() < len(y_fail) else None,
            "mmd": round(float(roc_auc_score(y_fail, [r["mmd"] for r, _, _, _ in shift_records])), 4) if 0 < y_fail.sum() < len(y_fail) else None,
            "ks": round(float(roc_auc_score(y_fail, [r["ks"] for r, _, _, _ in shift_records])), 4) if 0 < y_fail.sum() < len(y_fail) else None,
            "r_w1": round(float(roc_auc_score(y_fail, [r["r_w1"] for r, _, _, _ in shift_records])), 4) if 0 < y_fail.sum() < len(y_fail) else None,
        },
        "small_labeled_target_sample": {},
    }
    rng = np.random.default_rng(42)
    for k in (10, 25, 50, 100):
        draw_aucs = []
        for _ in range(20):
            risk_scores = []
            for r, yte, yp, _ in shift_records:
                idx = rng.choice(len(yte), size=min(k, len(yte)), replace=False)
                yk, pk = yte[idx], yp[idx]
                if len(np.unique(yk)) < 2:
                    est_mcc = 0.0
                else:
                    est_mcc = float(matthews_corrcoef(yk, pk))
                risk_scores.append(1.0 - est_mcc)
            if 0 < y_fail.sum() < len(y_fail):
                draw_aucs.append(float(roc_auc_score(y_fail, risk_scores)))
        small_lbl_out["small_labeled_target_sample"][f"k_{k}"] = {
            "mean_auroc": round(float(np.mean(draw_aucs)), 4) if draw_aucs else None,
            "std_auroc": round(float(np.std(draw_aucs)), 4) if draw_aucs else None,
        }
    print("  Small-label audit:", json.dumps(small_lbl_out, indent=2))

    print("=== Stage 4f: Approved Stretch-Goal Methods on Unseen Lab 3 (Single Shot) ===")
    stretch_out = {}
    for sl in ("lab1_ctu_iot23", "lab2_farmflow"):
        tr, va, _ = splits[(sl, "ext_a_zeek_ip")]
        _, _, te3 = splits[("lab3_synth_unseen", "ext_a_zeek_ip")]
        Xtr = tr[FEATURES_5_CORE].to_numpy(dtype=np.float64)
        ytr = tr["label"].to_numpy(dtype=int)
        Xva = va[FEATURES_5_CORE].to_numpy(dtype=np.float64)
        yva = va["label"].to_numpy(dtype=int)
        Xte = te3[FEATURES_5_CORE].to_numpy(dtype=np.float64)
        yte = te3["label"].to_numpy(dtype=int)
        base_rf, _ = _eval_transfer_cell(tr, va, te3, "random_forest")
        res_st = _rank_ecdf_stretch(Xtr, ytr, Xva, yva, Xte, yte, model="random_forest", seed=42)
        stretch_out[f"{sl}_to_lab3_synth_unseen"] = {"baseline_rf": base_rf, **res_st}
        print(f"  {sl}->lab3: base_MCC={base_rf['mcc']:+.4f}, RankECDF+CORAL={res_st['rank_ecdf_coral_mcc']:+.4f}, 2-GMM={res_st['gmm2_mcc']} (abs={res_st['gmm2_abstained']})")

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "protocol_ref": "configs/stage4_full_study_protocol.yaml",
        "regime_summary": regime_summary,
        "matrix_rows": matrix_rows,
        "single_variable_ablations": abl_results,
        "controls": controls,
        "small_labeled_sample_audit": small_lbl_out,
        "low_prevalence_false_alerts": low_prev_records,
        "stretch_goal_unseen_lab3": stretch_out,
        "runtime_s": round(time.time() - t0, 1),
    }
    with open(OUT_PATH, "w") as f:
        json.dump(payload, f, indent=2)
    print(f"\nSaved {OUT_PATH} in {payload['runtime_s']:.1f}s")


if __name__ == "__main__":
    main()
