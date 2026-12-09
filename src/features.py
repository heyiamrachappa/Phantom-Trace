"""Canonical feature schemas, dataset mappers (SI units), and unsupervised domain alignment."""

import numpy as np
import pandas as pd
from sklearn.preprocessing import QuantileTransformer, StandardScaler

FEATURES_20 = [
    "flow_duration", "flow_packet_count", "flow_bytes",
    "flow_syn_ratio", "flow_ack_ratio", "flow_rst_ratio", "flow_fin_ratio",
    "flow_size_mean", "flow_size_var",
    "flow_interval_mean", "flow_interval_var",
    "host_port_entropy", "host_dst_entropy", "host_dst_diversity",
    "host_syn_ratio", "host_failed_flow_ratio",
    "host_packet_rate", "host_interval_mean", "host_interval_var", "host_packet_size_var",
]

FEATURES_11 = FEATURES_20[:11]
HOST_FEATURES = FEATURES_20[11:]

# Features genuinely observed in BOTH CIC-IDS-2017 and UNSW-NB15
FEATURES_7_COMMON = [
    "flow_duration", "flow_packet_count", "flow_bytes",
    "flow_syn_ratio", "flow_rst_ratio", "flow_size_mean", "flow_interval_mean",
]

# Strict common-support features observed across ALL three corpora (CIC, UNSW, NF-ToN-IoT-v2)
FEATURES_5_CORE = [
    "flow_duration", "flow_packet_count", "flow_bytes",
    "flow_size_mean", "flow_interval_mean",
]


def _pick_col(df: pd.DataFrame, *candidates: str) -> pd.Series:
    for c in candidates:
        if c in df.columns:
            return pd.to_numeric(df[c], errors="coerce").fillna(0.0)
    raise KeyError(f"None of {candidates} found in DataFrame columns.")


def map_cic_df(
    df_raw: pd.DataFrame,
    attack_labels: list[str],
    dataset_source: str,
    unit_mode: str = "si",
    keep_meta_cols: list[str] | None = None,
) -> pd.DataFrame:
    """Map raw or Engelen-improved CIC-IDS-2017 flows to canonical features.

    Args:
        unit_mode: 'si' converts Flow Duration, Flow IAT Mean, and Flow IAT Std^2 to seconds/s^2.
                   'raw_exported' keeps Flow IAT Mean/Std^2 in microseconds (legacy ablation).
    """
    df = df_raw.copy()
    df.columns = df.columns.str.strip()
    df["Label"] = df["Label"].astype(str).str.strip()
    mask = df["Label"].isin(attack_labels + ["BENIGN"])
    df = df.loc[mask].copy()

    out = pd.DataFrame(index=df.index)
    out["flow_duration"] = _pick_col(df, "Flow Duration") / 1e6
    fwd_pkts = _pick_col(df, "Total Fwd Packets", "Total Fwd Packet")
    bwd_pkts = _pick_col(df, "Total Backward Packets", "Total Bwd packets")
    fwd_bytes = _pick_col(df, "Total Length of Fwd Packets", "Total Length of Fwd Packet")
    bwd_bytes = _pick_col(df, "Total Length of Bwd Packets", "Total Length of Bwd Packet")

    out["flow_packet_count"] = fwd_pkts + bwd_pkts
    out["flow_bytes"] = fwd_bytes + bwd_bytes
    pkt_safe = out["flow_packet_count"].replace(0, np.nan)

    out["flow_syn_ratio"] = (_pick_col(df, "SYN Flag Count") / pkt_safe).fillna(0.0)
    out["flow_ack_ratio"] = (_pick_col(df, "ACK Flag Count") / pkt_safe).fillna(0.0)
    out["flow_rst_ratio"] = (_pick_col(df, "RST Flag Count") / pkt_safe).fillna(0.0)
    out["flow_fin_ratio"] = (_pick_col(df, "FIN Flag Count") / pkt_safe).fillna(0.0)
    out["flow_size_mean"] = _pick_col(df, "Packet Length Mean")
    out["flow_size_var"] = _pick_col(df, "Packet Length Variance")

    iat_mean = _pick_col(df, "Flow IAT Mean")
    iat_var = _pick_col(df, "Flow IAT Std") ** 2
    if unit_mode == "si":
        out["flow_interval_mean"] = iat_mean / 1e6
        out["flow_interval_var"] = iat_var / 1e12
    else:
        out["flow_interval_mean"] = iat_mean
        out["flow_interval_var"] = iat_var

    out["label"] = (df["Label"] != "BENIGN").astype(int)
    out["attack_type"] = df["Label"]
    out["dataset_source"] = dataset_source

    if keep_meta_cols:
        for col in keep_meta_cols:
            if col in df.columns:
                out[col] = df[col].values

    return out.fillna(0.0).replace([np.inf, -np.inf], 0.0)


def map_unsw_df(
    df_raw: pd.DataFrame,
    attack_cat_target: str = "Reconnaissance",
    benign_ratio: int = 2,
    random_state: int = 42,
    unit_mode: str = "si",
) -> pd.DataFrame:
    """Map UNSW-NB15 rows (training/testing CSV or UNSW-NB15_1.csv) to canonical SI features."""
    df = df_raw.copy()
    df["attack_cat"] = df["attack_cat"].astype(str).str.strip()
    att_mask = df["attack_cat"].str.lower() == attack_cat_target.lower()
    ben_mask = df["attack_cat"].str.lower() == "normal"

    n_att = int(att_mask.sum())
    ben_sub = df.loc[ben_mask].sample(n=min(n_att * benign_ratio, int(ben_mask.sum())), random_state=random_state)
    sub = pd.concat([df.loc[att_mask], ben_sub]).sample(frac=1.0, random_state=random_state)

    out = pd.DataFrame(index=sub.index)
    out["flow_duration"] = _pick_col(sub, "dur")
    spkts = _pick_col(sub, "spkts", "Spkts")
    dpkts = _pick_col(sub, "dpkts", "Dpkts")
    sbytes = _pick_col(sub, "sbytes")
    dbytes = _pick_col(sub, "dbytes")

    out["flow_packet_count"] = spkts + dpkts
    out["flow_bytes"] = sbytes + dbytes
    pkt_safe = out["flow_packet_count"].replace(0, np.nan)

    state = sub["state"].astype(str).str.strip().str.upper().fillna("")
    out["flow_syn_ratio"] = state.isin(["SYN", "S0", "S1"]).astype(float)
    out["flow_ack_ratio"] = 0.0
    out["flow_rst_ratio"] = state.isin(["RST", "RSTO", "RSTR", "RSTRH"]).astype(float)
    out["flow_fin_ratio"] = 0.0
    out["flow_size_mean"] = (out["flow_bytes"] / pkt_safe).fillna(0.0)
    out["flow_size_var"] = 0.0

    sinpkt = _pick_col(sub, "sintpkt", "sinpkt", "Sintpkt")
    dinpkt = _pick_col(sub, "dintpkt", "dinpkt", "Dintpkt")
    iat_ms = (sinpkt + dinpkt) / 2.0
    out["flow_interval_mean"] = (iat_ms / 1000.0) if unit_mode == "si" else iat_ms
    out["flow_interval_var"] = 0.0

    out["label"] = (sub["attack_cat"].str.lower() == attack_cat_target.lower()).astype(int)
    out["attack_type"] = sub["attack_cat"]
    out["dataset_source"] = "unsw_nb15"
    return out.fillna(0.0).replace([np.inf, -np.inf], 0.0)


def map_ton_iot_df(
    df_raw: pd.DataFrame,
    attack_labels: list[str],
    keep_meta_cols: list[str] | None = None,
) -> pd.DataFrame:
    """Map NF-ToN-IoT-v2 flows (seconds) with optional source IP preservation."""
    df = df_raw[df_raw["Attack"].isin(attack_labels + ["Benign"])].copy()
    out = pd.DataFrame(index=df.index)
    out["flow_duration"] = pd.to_numeric(df["FLOW_DURATION_MILLISECONDS"], errors="coerce").fillna(0.0) / 1000.0
    out["flow_packet_count"] = (
        pd.to_numeric(df["IN_PKTS"], errors="coerce").fillna(0.0)
        + pd.to_numeric(df["OUT_PKTS"], errors="coerce").fillna(0.0)
    )
    out["flow_bytes"] = (
        pd.to_numeric(df["IN_BYTES"], errors="coerce").fillna(0.0)
        + pd.to_numeric(df["OUT_BYTES"], errors="coerce").fillna(0.0)
    )
    pkt_safe = out["flow_packet_count"].replace(0, np.nan)
    out["flow_syn_ratio"] = 0.0
    out["flow_ack_ratio"] = 0.0
    out["flow_rst_ratio"] = 0.0
    out["flow_fin_ratio"] = 0.0
    out["flow_size_mean"] = (out["flow_bytes"] / pkt_safe).fillna(0.0)
    out["flow_size_var"] = 0.0
    out["flow_interval_mean"] = (out["flow_duration"] / pkt_safe).fillna(0.0)
    out["flow_interval_var"] = 0.0

    out["label"] = (df["Attack"] != "Benign").astype(int)
    out["attack_type"] = df["Attack"]
    out["dataset_source"] = "nf_ton_iot_v2"
    if keep_meta_cols:
        for col in keep_meta_cols:
            if col in df.columns:
                out[col] = df[col].values
    return out.fillna(0.0).replace([np.inf, -np.inf], 0.0)


def standardize_units(df: pd.DataFrame, source_hint: str | None = None) -> pd.DataFrame:
    """Convert exported raw-unit DataFrames into SI seconds / seconds^2."""
    out = df.copy()
    if source_hint == "cic":
        out["flow_interval_mean"] = out["flow_interval_mean"] / 1e6
        if "flow_interval_var" in out.columns:
            out["flow_interval_var"] = out["flow_interval_var"] / 1e12
        return out
    if source_hint == "unsw":
        out["flow_interval_mean"] = out["flow_interval_mean"] / 1000.0
        return out
    if source_hint in ("ton", "synthetic"):
        return out
    src = out["dataset_source"].astype(str).str.lower()
    cic_mask = src.str.contains("cic", na=False)
    unsw_mask = src.str.contains("unsw", na=False)
    out.loc[cic_mask, "flow_interval_mean"] = out.loc[cic_mask, "flow_interval_mean"] / 1e6
    if "flow_interval_var" in out.columns:
        out.loc[cic_mask, "flow_interval_var"] = out.loc[cic_mask, "flow_interval_var"] / 1e12
    out.loc[unsw_mask, "flow_interval_mean"] = out.loc[unsw_mask, "flow_interval_mean"] / 1000.0
    return out


def align_unlabeled_quantile(
    X_source: np.ndarray,
    X_val: np.ndarray,
    X_target_unlabeled: np.ndarray,
    seed: int = 42,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Label-free target marginal alignment using QuantileTransformer fitted separately."""
    qt_src = QuantileTransformer(n_quantiles=min(1000, len(X_source)), output_distribution="normal", random_state=seed)
    qt_tgt = QuantileTransformer(n_quantiles=min(1000, len(X_target_unlabeled)), output_distribution="normal", random_state=seed)
    Xs = qt_src.fit_transform(X_source)
    Xv = qt_src.transform(X_val)
    Xt = qt_tgt.fit_transform(X_target_unlabeled)
    return Xs, Xv, Xt


def align_unlabeled_coral(
    X_source: np.ndarray,
    X_val: np.ndarray,
    X_target_unlabeled: np.ndarray,
    reg: float = 1.0,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Unsupervised Correlation Alignment (CORAL; Sun et al., 2016) with zero target labels."""
    sc_s = StandardScaler()
    Xs = sc_s.fit_transform(X_source)
    Xv = sc_s.transform(X_val)

    sc_t = StandardScaler()
    Xt = sc_t.fit_transform(X_target_unlabeled)

    cov_s = np.cov(Xs, rowvar=False) + reg * np.eye(Xs.shape[1])
    cov_t = np.cov(Xt, rowvar=False) + reg * np.eye(Xt.shape[1])

    eval_s, evec_s = np.linalg.eigh(cov_s)
    eval_t, evec_t = np.linalg.eigh(cov_t)
    whiten_s = evec_s @ np.diag(1.0 / np.sqrt(np.maximum(eval_s, 1e-6))) @ evec_s.T
    color_t = evec_t @ np.diag(np.sqrt(np.maximum(eval_t, 1e-6))) @ evec_t.T

    Xs_aligned = (Xs - Xs.mean(axis=0)) @ whiten_s @ color_t + Xt.mean(axis=0)
    Xv_aligned = (Xv - Xs.mean(axis=0)) @ whiten_s @ color_t + Xt.mean(axis=0)
    return Xs_aligned, Xv_aligned, Xt
