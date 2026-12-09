"""Canonical feature schemas, dataset mappers, and SI unit standardization."""

from pathlib import Path
import numpy as np
import pandas as pd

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
    "flow_syn_ratio", "flow_fin_ratio", "flow_size_mean", "flow_interval_mean",
]

# Strictly continuous core features observed in CIC-IDS-2017, UNSW-NB15, and NF-ToN-IoT-v2
FEATURES_5_CORE = [
    "flow_duration", "flow_packet_count", "flow_bytes",
    "flow_size_mean", "flow_interval_mean",
]

CIC_MAPPING = {
    "flow_duration": ("Flow Duration", "direct", "microseconds -> seconds (/ 1e6)"),
    "flow_packet_count": ("Total Fwd Packets + Total Backward Packets", "computed", "sum fwd+bwd packets"),
    "flow_bytes": ("Total Length of Fwd Packets + Total Length of Bwd Packets", "computed", "sum fwd+bwd bytes"),
    "flow_syn_ratio": ("SYN Flag Count / flow_packet_count", "computed", "flag count / total packets"),
    "flow_ack_ratio": ("ACK Flag Count / flow_packet_count", "computed", "flag count / total packets"),
    "flow_rst_ratio": ("RST Flag Count / flow_packet_count", "computed", "flag count / total packets"),
    "flow_fin_ratio": ("FIN Flag Count / flow_packet_count", "computed", "flag count / total packets"),
    "flow_size_mean": ("Packet Length Mean", "direct", "mean packet size (bytes)"),
    "flow_size_var": ("Packet Length Variance", "direct", "variance of packet sizes (B^2)"),
    "flow_interval_mean": ("Flow IAT Mean", "direct", "as-exported in microseconds"),
    "flow_interval_var": ("Flow IAT Std^2", "approximated", "as-exported in microseconds^2"),
}

UNSW_MAPPING = {
    "flow_duration": ("dur", "direct", "seconds"),
    "flow_packet_count": ("spkts + dpkts", "computed", "sum source + dest packets"),
    "flow_bytes": ("sbytes + dbytes", "computed", "sum source + dest bytes"),
    "flow_syn_ratio": ("state in {SYN, S0, S1}", "approximated", "binary indicator from connection state"),
    "flow_ack_ratio": ("N/A", "unavailable", "set to 0.0"),
    "flow_rst_ratio": ("state in {RST, RSTO, RSTR, RSTRH}", "approximated", "binary indicator from connection state"),
    "flow_fin_ratio": ("N/A", "unavailable", "set to 0.0"),
    "flow_size_mean": ("(sbytes + dbytes) / (spkts + dpkts)", "computed", "mean bytes per packet"),
    "flow_size_var": ("N/A", "unavailable", "set to 0.0"),
    "flow_interval_mean": ("(sintpkt + dintpkt) / 2", "approximated", "as-exported in milliseconds"),
    "flow_interval_var": ("N/A", "unavailable", "set to 0.0"),
}

TON_MAPPING = {
    "flow_duration": ("FLOW_DURATION_MILLISECONDS / 1000", "computed", "milliseconds -> seconds"),
    "flow_packet_count": ("IN_PKTS + OUT_PKTS", "computed", "sum in + out packets"),
    "flow_bytes": ("IN_BYTES + OUT_BYTES", "computed", "sum in + out bytes"),
    "flow_syn_ratio": ("N/A", "unavailable", "set to 0.0"),
    "flow_ack_ratio": ("N/A", "unavailable", "set to 0.0"),
    "flow_rst_ratio": ("N/A", "unavailable", "set to 0.0"),
    "flow_fin_ratio": ("N/A", "unavailable", "set to 0.0"),
    "flow_size_mean": ("flow_bytes / flow_packet_count", "computed", "mean bytes per packet"),
    "flow_size_var": ("N/A", "unavailable", "set to 0.0"),
    "flow_interval_mean": ("flow_duration / flow_packet_count", "approximated", "derived mean interval in seconds"),
    "flow_interval_var": ("N/A", "unavailable", "set to 0.0"),
}


def standardize_units(df: pd.DataFrame, source_hint: str | None = None) -> pd.DataFrame:
    """Convert exported temporal features into consistent SI seconds and seconds^2.

    Args:
        df: Split or mapped DataFrame containing exported feature columns.
        source_hint: Optional corpus identifier ('cic', 'unsw', 'ton', 'synthetic').
            When None, infers row-level corpus origin from `dataset_source`.
    """
    out = df.copy()
    if source_hint == "cic":
        out["flow_interval_mean"] = out["flow_interval_mean"] / 1e6
        out["flow_interval_var"] = out["flow_interval_var"] / 1e12
        return out
    if source_hint == "unsw":
        out["flow_interval_mean"] = out["flow_interval_mean"] / 1000.0
        return out
    if source_hint in ("ton", "synthetic"):
        return out

    if "dataset_source" not in out.columns:
        raise ValueError("Cannot infer corpus units without `dataset_source` or `source_hint`.")

    src = out["dataset_source"].astype(str).str.lower()
    cic_mask = src.str.contains("cic", na=False)
    unsw_mask = src.str.contains("unsw", na=False)

    out.loc[cic_mask, "flow_interval_mean"] = out.loc[cic_mask, "flow_interval_mean"] / 1e6
    out.loc[cic_mask, "flow_interval_var"] = out.loc[cic_mask, "flow_interval_var"] / 1e12
    out.loc[unsw_mask, "flow_interval_mean"] = out.loc[unsw_mask, "flow_interval_mean"] / 1000.0
    return out


def harmonize_cic_first_pass(df: pd.DataFrame) -> pd.DataFrame:
    """Apply legacy first-pass IAT harmonization (CIC divided, UNSW untouched as seconds)."""
    out = df.copy()
    src = out["dataset_source"].astype(str).str.lower()
    cic_mask = src.str.contains("cic", na=False)
    out.loc[cic_mask, "flow_interval_mean"] = out.loc[cic_mask, "flow_interval_mean"] / 1e6
    out.loc[cic_mask, "flow_interval_var"] = out.loc[cic_mask, "flow_interval_var"] / 1e12
    return out


def map_cic_friday(df_raw: pd.DataFrame) -> pd.DataFrame:
    """Map raw CIC-IDS-2017 Friday PortScan table to canonical 20-feature layout."""
    df = df_raw.copy()
    df.columns = df.columns.str.strip()
    out = pd.DataFrame(index=df.index)
    out["flow_duration"] = pd.to_numeric(df["Flow Duration"], errors="coerce").fillna(0) / 1e6
    out["flow_packet_count"] = (
        pd.to_numeric(df["Total Fwd Packets"], errors="coerce").fillna(0)
        + pd.to_numeric(df["Total Backward Packets"], errors="coerce").fillna(0)
    )
    out["flow_bytes"] = (
        pd.to_numeric(df["Total Length of Fwd Packets"], errors="coerce").fillna(0)
        + pd.to_numeric(df["Total Length of Bwd Packets"], errors="coerce").fillna(0)
    )
    pkt_safe = out["flow_packet_count"].replace(0, np.nan)
    out["flow_syn_ratio"] = pd.to_numeric(df["SYN Flag Count"], errors="coerce").fillna(0) / pkt_safe
    out["flow_ack_ratio"] = pd.to_numeric(df["ACK Flag Count"], errors="coerce").fillna(0) / pkt_safe
    out["flow_rst_ratio"] = pd.to_numeric(df["RST Flag Count"], errors="coerce").fillna(0) / pkt_safe
    out["flow_fin_ratio"] = pd.to_numeric(df["FIN Flag Count"], errors="coerce").fillna(0) / pkt_safe
    out["flow_size_mean"] = pd.to_numeric(df["Packet Length Mean"], errors="coerce").fillna(0)
    out["flow_size_var"] = pd.to_numeric(df["Packet Length Variance"], errors="coerce").fillna(0)
    out["flow_interval_mean"] = pd.to_numeric(df["Flow IAT Mean"], errors="coerce").fillna(0)
    iat_std = pd.to_numeric(df["Flow IAT Std"], errors="coerce").fillna(0)
    out["flow_interval_var"] = iat_std ** 2
    for col in HOST_FEATURES:
        out[col] = 0.0
    out["label"] = (df["Label"].str.strip() != "BENIGN").astype(int)
    out["attack_type"] = df["Label"].str.strip()
    out["dataset_source"] = "cic_ids_2017_friday_portscan"
    out = out.fillna(0.0).replace([np.inf, -np.inf], 0.0)
    return out


def map_unsw_nb15(df_raw: pd.DataFrame, random_state: int = 42) -> pd.DataFrame:
    """Map raw UNSW-NB15_1.csv subset (1,759 Recon + 3,518 Benign) to canonical 20-feature layout."""
    recon_mask = df_raw["attack_cat"].astype(str).str.strip().str.lower() == "reconnaissance"
    benign_mask = pd.to_numeric(df_raw["label"], errors="coerce") == 0
    n_recon = int(recon_mask.sum())
    benign_idx = df_raw[benign_mask].sample(n=min(n_recon * 2, int(benign_mask.sum())), random_state=random_state).index
    df_sub = pd.concat([df_raw[recon_mask], df_raw.loc[benign_idx]])

    out = pd.DataFrame(index=df_sub.index)
    out["flow_duration"] = pd.to_numeric(df_sub["dur"], errors="coerce").fillna(0)
    spkts = pd.to_numeric(df_sub["spkts"], errors="coerce").fillna(0)
    dpkts = pd.to_numeric(df_sub["dpkts"], errors="coerce").fillna(0)
    sbytes = pd.to_numeric(df_sub["sbytes"], errors="coerce").fillna(0)
    dbytes = pd.to_numeric(df_sub["dbytes"], errors="coerce").fillna(0)
    out["flow_packet_count"] = spkts + dpkts
    out["flow_bytes"] = sbytes + dbytes
    pkt_safe = out["flow_packet_count"].replace(0, np.nan)

    state = df_sub["state"].astype(str).str.strip().str.upper().fillna("")
    out["flow_syn_ratio"] = state.isin(["SYN", "S0", "S1"]).astype(float)
    out["flow_ack_ratio"] = 0.0
    out["flow_rst_ratio"] = state.isin(["RST", "RSTO", "RSTR", "RSTRH"]).astype(float)
    out["flow_fin_ratio"] = 0.0
    out["flow_size_mean"] = out["flow_bytes"] / pkt_safe
    out["flow_size_var"] = 0.0
    sintpkt = pd.to_numeric(df_sub["sintpkt"], errors="coerce").fillna(0)
    dintpkt = pd.to_numeric(df_sub["dintpkt"], errors="coerce").fillna(0)
    out["flow_interval_mean"] = (sintpkt + dintpkt) / 2.0
    out["flow_interval_var"] = 0.0
    for col in HOST_FEATURES:
        out[col] = 0.0
    out["label"] = pd.to_numeric(df_sub["label"], errors="coerce").fillna(0).astype(int)
    out["attack_type"] = df_sub["attack_cat"].astype(str).str.strip().fillna("benign")
    out["dataset_source"] = "unsw_nb15"
    out = out.fillna(0.0).replace([np.inf, -np.inf], 0.0)
    return out


def map_ton_iot(df_raw: pd.DataFrame) -> pd.DataFrame:
    """Map NF-ToN-IoT-v2 ('scanning' vs 'Benign') rows to canonical 20-feature layout."""
    df = df_raw[df_raw["Attack"].isin(["scanning", "Benign"])].copy()
    out = pd.DataFrame(index=df.index)
    out["flow_duration"] = pd.to_numeric(df["FLOW_DURATION_MILLISECONDS"], errors="coerce").fillna(0) / 1000.0
    out["flow_packet_count"] = (
        pd.to_numeric(df["IN_PKTS"], errors="coerce").fillna(0)
        + pd.to_numeric(df["OUT_PKTS"], errors="coerce").fillna(0)
    )
    out["flow_bytes"] = (
        pd.to_numeric(df["IN_BYTES"], errors="coerce").fillna(0)
        + pd.to_numeric(df["OUT_BYTES"], errors="coerce").fillna(0)
    )
    pkt_safe = out["flow_packet_count"].replace(0, np.nan)
    out["flow_size_mean"] = out["flow_bytes"] / pkt_safe
    out["flow_interval_mean"] = out["flow_duration"] / pkt_safe
    for col in [
        "flow_syn_ratio", "flow_ack_ratio", "flow_rst_ratio",
        "flow_fin_ratio", "flow_size_var", "flow_interval_var",
    ] + HOST_FEATURES:
        out[col] = 0.0
    out["label"] = (df["Attack"] == "scanning").astype(int)
    out = out[FEATURES_20 + ["label"]].fillna(0.0).replace([np.inf, -np.inf], 0.0)
    return out
