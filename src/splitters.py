"""V4 split constructors (cross-corpus, LODO, temporal, IP-disjoint temporal, balanced IP-capped ToN, DoS)."""

import io
import subprocess
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.model_selection import GroupShuffleSplit, train_test_split

from .features import FEATURES_11, map_cic2018_df, map_cic_df, map_ton_iot_df, map_unsw_df
from .loaders import MAPPED_DIR, SPLITS_DIR, load_cic2018_day, load_cic_improved_day, load_ton_iot_raw, load_unsw_full
from .metrics import kish_effective_sample_size

RANDOM_STATE = 42
SAVE_META = ["label", "dataset_source", "attack_type"]


def _save_partition(
    name: str,
    tr: pd.DataFrame,
    va: pd.DataFrame,
    te: pd.DataFrame,
    out_dir: Path = SPLITS_DIR,
    extra_meta: dict | None = None,
) -> dict:
    d = out_dir / name
    d.mkdir(parents=True, exist_ok=True)
    cols = [c for c in (FEATURES_11 + SAVE_META) if c in tr.columns]
    info: dict = {}
    for pname, df in [("train", tr), ("val", va), ("test", te)]:
        if (df["label"] == 0).sum() == 0 or (df["label"] == 1).sum() == 0:
            raise ValueError(f"Split {name}/{pname} missing one class! counts={df['label'].value_counts().to_dict()}")
        df[cols].reset_index(drop=True).to_parquet(d / f"{pname}.parquet", index=False)
        id_cols = [c for c in ["source_corpus", "source_row_id", "Timestamp", "Src IP", "IPV4_SRC_ADDR", "label"] if c in df.columns]
        if id_cols:
            df[id_cols].reset_index(drop=True).to_parquet(d / f"{pname}_ids.parquet", index=False, compression="zstd")
        n = int(len(df))
        pos = int((df["label"] == 1).sum())
        p_info = {
            "total": n,
            "recon_or_attack": pos,
            "benign": n - pos,
            "prevalence": round(pos / n, 4),
            "dup_pct_11": round(100.0 * float(df[FEATURES_11].duplicated().mean()), 2),
        }
        ip_col = "IPV4_SRC_ADDR" if "IPV4_SRC_ADDR" in df.columns else ("Src IP" if "Src IP" in df.columns else None)
        if ip_col is not None:
            p_info["cluster_stats"] = kish_effective_sample_size(df[ip_col].astype(str).to_numpy())
        info[pname] = p_info

    if extra_meta:
        info.update(extra_meta)
    return info


def _cap_per_ip_class(df: pd.DataFrame, ip_col: str, cap: int, seed: int = 42) -> pd.DataFrame:
    """Cap each (ip, label) cluster to at most `cap` rows without dropping small IPs."""
    parts = []
    rng = np.random.default_rng(seed)
    for (_, _), grp in df.groupby([ip_col, "label"], sort=True):
        if len(grp) > cap:
            idx = rng.choice(len(grp), size=cap, replace=False)
            parts.append(grp.iloc[idx])
        else:
            parts.append(grp)
    return pd.concat(parts, ignore_index=True).sample(frac=1.0, random_state=seed).reset_index(drop=True)


def _balanced_group_split_ton(
    df_mapped: pd.DataFrame,
    ip_col: str = "IPV4_SRC_ADDR",
    train_cap: int = 800,
    test_cap: int = 400,
    seed: int = 42,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict]:
    """Build IP-disjoint AND cluster-balanced ToN split across multiple attack & benign IPs."""
    att_ips = (
        df_mapped[df_mapped["label"] == 1]
        .groupby(ip_col)["label"]
        .count()
        .sort_values(ascending=False)
        .index.tolist()
    )
    # Stratified interleaved assignment across attack IPs (rank 0,3,6... -> tr; 1,4,7... -> te; etc.)
    tr_att_ips, va_att_ips, te_att_ips = set(), set(), set()
    for rank, ip in enumerate(att_ips):
        mod = rank % 6
        if mod in (0, 3, 5):
            tr_att_ips.add(ip)
        elif mod == 2:
            va_att_ips.add(ip)
        else:
            te_att_ips.add(ip)
    # Fallback safeguard if fewer than 6 attack IPs
    if len(va_att_ips) == 0 and len(tr_att_ips) >= 2:
        moved = next(iter(sorted(tr_att_ips)))
        tr_att_ips.remove(moved)
        va_att_ips.add(moved)

    rng = np.random.default_rng(seed)
    used_att = tr_att_ips | va_att_ips | te_att_ips
    pure_ben_ips = np.array(sorted(set(df_mapped[ip_col].unique()) - used_att))
    rng.shuffle(pure_ben_ips)
    n_b = len(pure_ben_ips)
    b1, b2 = int(0.55 * n_b), int(0.75 * n_b)
    tr_ips = tr_att_ips | set(pure_ben_ips[:b1])
    va_ips = va_att_ips | set(pure_ben_ips[b1:b2])
    te_ips = te_att_ips | set(pure_ben_ips[b2:])
    assert len(tr_ips & va_ips) == 0 and len(tr_ips & te_ips) == 0 and len(va_ips & te_ips) == 0

    df_tr_raw = df_mapped[df_mapped[ip_col].isin(tr_ips)]
    df_va_raw = df_mapped[df_mapped[ip_col].isin(va_ips)]
    df_te_raw = df_mapped[df_mapped[ip_col].isin(te_ips)]

    # Cap per IP/label to lift Kish N_eff out of single-host monopoly
    df_tr_c = _cap_per_ip_class(df_tr_raw, ip_col, train_cap, seed=seed)
    df_va_c = _cap_per_ip_class(df_va_raw, ip_col, train_cap // 2, seed=seed + 1)
    df_te_c = _cap_per_ip_class(df_te_raw, ip_col, test_cap, seed=seed + 2)

    # Cap train benign/attack totals at <=12,000 & val <=3,000 while keeping capped IP representation balanced
    def _cap_total(df_c, max_per_cls):
        p1 = df_c[df_c["label"] == 1]
        p0 = df_c[df_c["label"] == 0]
        if len(p1) > max_per_cls:
            p1 = p1.sample(n=max_per_cls, random_state=seed)
        if len(p0) > max_per_cls:
            p0 = p0.sample(n=max_per_cls, random_state=seed)
        return pd.concat([p1, p0], ignore_index=True).sample(frac=1.0, random_state=seed).reset_index(drop=True)

    df_tr = _cap_total(df_tr_c, 6000)
    df_va = _cap_total(df_va_c, 1500)
    df_te = _cap_total(df_te_c, 15000)

    meta = {
        "ip_counts": {
            "train_ips": int(df_tr[ip_col].nunique()),
            "val_ips": int(df_va[ip_col].nunique()),
            "test_ips": int(df_te[ip_col].nunique()),
            "train_att_ips": int(len(tr_att_ips)),
            "val_att_ips": int(len(va_att_ips)),
            "test_att_ips": int(len(te_att_ips)),
            "overlap": 0,
        }
    }
    return df_tr, df_va, df_te, meta


def _strat_sample_tv(df: pd.DataFrame, train_n: int = 10000, val_n: int = 2000, seed: int = 42):
    tv, _ = train_test_split(df, train_size=train_n + val_n, stratify=df["label"], random_state=seed)
    tr, va = train_test_split(tv, test_size=val_n, stratify=tv["label"], random_state=seed)
    return tr, va


def _bal_sample_tv(df: pd.DataFrame, n_att_tr: int = 5000, n_ben_tr: int = 5000, n_att_va: int = 1000, n_ben_va: int = 1000, seed: int = 42):
    a = df[df["label"] == 1].sample(n=n_att_tr + n_att_va, random_state=seed)
    b = df[df["label"] == 0].sample(n=n_ben_tr + n_ben_va, random_state=seed)
    tr = pd.concat([a.iloc[:n_att_tr], b.iloc[:n_ben_tr]]).sample(frac=1.0, random_state=seed)
    va = pd.concat([a.iloc[n_att_tr:], b.iloc[n_ben_tr:]]).sample(frac=1.0, random_state=seed)
    return tr, va


def build_v4_corpora_and_splits(raw_commit: str = "68df51f") -> dict:
    """Build derived SI Parquets across all 4 public corpora and all 22 V4 splits."""
    MAPPED_DIR.mkdir(parents=True, exist_ok=True)
    SPLITS_DIR.mkdir(parents=True, exist_ok=True)
    report: dict = {}

    # 1. UNSW-NB15
    unsw_raw = load_unsw_full()
    unsw_recon = map_unsw_df(unsw_raw, attack_cat_target="Reconnaissance", benign_ratio=2, random_state=RANDOM_STATE, unit_mode="si")
    unsw_recon["source_corpus"] = "unsw_nb15_recon"
    unsw_recon["source_row_id"] = unsw_recon.index
    unsw_recon.to_parquet(MAPPED_DIR / "unsw_recon_si.parquet", index=False)

    unsw_dos = map_unsw_df(unsw_raw, attack_cat_target="DoS", benign_ratio=2, random_state=RANDOM_STATE, unit_mode="si")
    unsw_dos["source_corpus"] = "unsw_nb15_dos"
    unsw_dos["source_row_id"] = unsw_dos.index
    unsw_dos.to_parquet(MAPPED_DIR / "unsw_dos_si.parquet", index=False)

    # 2. Cleaned CIC-IDS-2017 (Thursday Recon, Friday PortScan+DDoS, Wednesday DoS)
    cic_cols = [
        "Src IP", "Dst IP", "Timestamp", "Flow Duration",
        "Total Fwd Packet", "Total Bwd packets",
        "Total Length of Fwd Packet", "Total Length of Bwd Packet",
        "Packet Length Mean", "Packet Length Variance",
        "Flow IAT Mean", "Flow IAT Std",
        "SYN Flag Count", "ACK Flag Count", "RST Flag Count", "FIN Flag Count",
        "Label",
    ]
    thu_raw = load_cic_improved_day("thursday", usecols=cic_cols)
    thu_recon = map_cic_df(thu_raw, ["Infiltration - Portscan"], "cic2017_improved_thu", unit_mode="si", keep_meta_cols=["Timestamp", "Src IP"])
    thu_recon["source_corpus"] = "cic2017_improved_thursday"
    thu_recon["source_row_id"] = thu_recon.index

    fri_raw = load_cic_improved_day("friday", usecols=cic_cols)
    fri_recon = map_cic_df(fri_raw, ["Portscan"], "cic2017_improved_fri", unit_mode="si", keep_meta_cols=["Timestamp", "Src IP"])
    fri_recon["source_corpus"] = "cic2017_improved_friday"
    fri_recon["source_row_id"] = fri_recon.index
    fri_recon.to_parquet(MAPPED_DIR / "cic_improved_friday_portscan_si.parquet", index=False)

    fri_ddos = map_cic_df(fri_raw, ["DDoS"], "cic2017_improved_fri_ddos", unit_mode="si", keep_meta_cols=["Timestamp", "Src IP"])
    fri_ddos["source_corpus"] = "cic2017_improved_friday_ddos"
    fri_ddos["source_row_id"] = fri_ddos.index

    wed_raw = load_cic_improved_day("wednesday", usecols=cic_cols)
    wed_dos = map_cic_df(
        wed_raw,
        ["DoS Hulk", "DoS GoldenEye", "DoS Slowloris", "DoS Slowhttptest"],
        "cic2017_improved_wed",
        unit_mode="si",
        keep_meta_cols=["Timestamp", "Src IP"],
    )
    wed_dos["source_corpus"] = "cic2017_improved_wednesday"
    wed_dos["source_row_id"] = wed_dos.index

    # Original Raw CIC-IDS-2017 Friday PortScan (for cleaning audit)
    raw_blob = subprocess.check_output(
        ["git", "show", f"{raw_commit}:dataset/public/cic-ids-2017/Friday-WorkingHours-Afternoon-PortScan.pcap_ISCX.csv.parquet"]
    )
    cic_orig_df = pd.read_parquet(io.BytesIO(raw_blob))
    cic_orig_si = map_cic_df(cic_orig_df, ["PortScan"], "cic2017_original_fri", unit_mode="si")
    cic_orig_si["source_corpus"] = "cic2017_original_friday"
    cic_orig_si["source_row_id"] = np.arange(len(cic_orig_si))
    cic_orig_si.to_parquet(MAPPED_DIR / "cic_raw_friday_portscan_si.parquet", index=False)

    # 3. CSE-CIC-IDS2018 (Thursday Infilteration Recon, Friday DoS)
    c18_cols = [
        "Timestamp", "Flow Duration", "Tot Fwd Pkts", "Tot Bwd Pkts",
        "TotLen Fwd Pkts", "TotLen Bwd Pkts", "Pkt Len Mean", "Pkt Len Var",
        "Flow IAT Mean", "Flow IAT Std", "SYN Flag Cnt", "ACK Flag Cnt", "RST Flag Cnt", "FIN Flag Cnt", "Label",
    ]
    c18_rec_raw = load_cic2018_day("Thursday-01-03-2018.csv", usecols=c18_cols)
    c18_recon = map_cic2018_df(c18_rec_raw, ["Infilteration"], "cse_cic_ids2018_recon", unit_mode="si", keep_meta_cols=["Timestamp"])
    c18_recon["source_corpus"] = "cse_cic_ids2018_recon"
    c18_recon["source_row_id"] = np.arange(len(c18_recon))
    c18_recon.to_parquet(MAPPED_DIR / "cic2018_recon_si.parquet", index=False)

    c18_dos_raw = load_cic2018_day("Friday-16-02-2018.csv", usecols=c18_cols)
    c18_dos_mapped = map_cic2018_df(c18_dos_raw, ["DoS attacks-Hulk", "DoS attacks-SlowHTTPTest"], "cse_cic_ids2018_dos", unit_mode="si", keep_meta_cols=["Timestamp"])
    c18_dos = pd.concat([
        c18_dos_mapped[c18_dos_mapped["label"] == 1].sample(n=40000, random_state=RANDOM_STATE),
        c18_dos_mapped[c18_dos_mapped["label"] == 0].sample(n=60000, random_state=RANDOM_STATE),
    ]).sample(frac=1.0, random_state=RANDOM_STATE).reset_index(drop=True)
    c18_dos["source_corpus"] = "cse_cic_ids2018_dos"
    c18_dos["source_row_id"] = np.arange(len(c18_dos))
    c18_dos.to_parquet(MAPPED_DIR / "cic2018_dos_si.parquet", index=False)

    # 4. NF-ToN-IoT-v2 (both sample for standard/cross-corpus AND full scanning/dos IP pool for balanced host-wise!)
    ton_cols = ["IPV4_SRC_ADDR", "FLOW_DURATION_MILLISECONDS", "IN_PKTS", "OUT_PKTS", "IN_BYTES", "OUT_BYTES", "Attack"]
    ton_raw = load_ton_iot_raw(usecols=ton_cols)

    ton_rec_raw = pd.concat([
        ton_raw[ton_raw["Attack"] == "scanning"].sample(n=100000, random_state=RANDOM_STATE),
        ton_raw[ton_raw["Attack"] == "Benign"].sample(n=100000, random_state=RANDOM_STATE),
    ])
    ton_recon = map_ton_iot_df(ton_rec_raw, ["scanning"], keep_meta_cols=["IPV4_SRC_ADDR"])
    ton_recon["source_corpus"] = "nf_ton_iot_v2"
    ton_recon["source_row_id"] = ton_recon.index
    ton_recon.to_parquet(MAPPED_DIR / "ton_iot_recon_si.parquet", index=False)

    ton_dos_raw = pd.concat([
        ton_raw[ton_raw["Attack"].isin(["dos", "ddos"])].sample(n=50000, random_state=RANDOM_STATE),
        ton_raw[ton_raw["Attack"] == "Benign"].sample(n=75000, random_state=RANDOM_STATE),
    ])
    ton_dos = map_ton_iot_df(ton_dos_raw, ["dos", "ddos"], keep_meta_cols=["IPV4_SRC_ADDR"])
    ton_dos["source_corpus"] = "nf_ton_iot_v2"
    ton_dos["source_row_id"] = ton_dos.index
    ton_dos.to_parquet(MAPPED_DIR / "ton_iot_dos_si.parquet", index=False)

    # Full IP-diverse pool from NF-ToN-IoT-v2 (keeping all minor scanning/dos IPs!)
    ton_rec_pool = map_ton_iot_df(ton_raw[ton_raw["Attack"].isin(["scanning", "Benign"])], ["scanning"], keep_meta_cols=["IPV4_SRC_ADDR"])
    ton_rec_pool["source_corpus"] = "nf_ton_iot_v2"
    ton_rec_pool["source_row_id"] = ton_rec_pool.index

    ton_dos_pool = map_ton_iot_df(ton_raw[ton_raw["Attack"].isin(["dos", "ddos", "Benign"])], ["dos", "ddos"], keep_meta_cols=["IPV4_SRC_ADDR"])
    ton_dos_pool["source_corpus"] = "nf_ton_iot_v2"
    ton_dos_pool["source_row_id"] = ton_dos_pool.index

    # =========================================================================
    # Build 22 V4 Benchmark Splits
    # =========================================================================
    # Reusable balanced train/val pools for Recon
    u_rec_tr, u_rec_va = _strat_sample_tv(unsw_recon, 10000, 2000, RANDOM_STATE)
    c17_rec_tr, c17_rec_va = _bal_sample_tv(fri_recon, 5000, 5000, 1000, 1000, RANDOM_STATE)
    c18_rec_tr, c18_rec_va = _bal_sample_tv(c18_recon, 5000, 5000, 1000, 1000, RANDOM_STATE)
    ton_rec_tr, ton_rec_va = _bal_sample_tv(ton_recon, 5000, 5000, 1000, 1000, RANDOM_STATE)

    # --- A. Temporal Cohorts (Natural + True IP-Disjoint Next-Day) ---
    thu_sorted = thu_recon.sort_values("Timestamp").reset_index(drop=True)
    thu_ts = pd.to_datetime(thu_sorted["Timestamp"])
    cut_80, cut_85 = thu_ts.quantile(0.80), thu_ts.quantile(0.85)
    tw_tr_p, tw_va_p = thu_sorted[thu_ts <= cut_80], thu_sorted[thu_ts >= cut_85]
    tw_tr = pd.concat([
        tw_tr_p[tw_tr_p["label"] == 1].sample(n=min(5000, int((tw_tr_p["label"] == 1).sum())), random_state=RANDOM_STATE),
        tw_tr_p[tw_tr_p["label"] == 0].sample(n=min(7000, int((tw_tr_p["label"] == 0).sum())), random_state=RANDOM_STATE),
    ]).sort_values("Timestamp")
    tw_va = pd.concat([
        tw_va_p[tw_va_p["label"] == 1].sample(n=min(1000, int((tw_va_p["label"] == 1).sum())), random_state=RANDOM_STATE),
        tw_va_p[tw_va_p["label"] == 0].sample(n=min(2000, int((tw_va_p["label"] == 0).sum())), random_state=RANDOM_STATE),
    ]).sort_values("Timestamp")
    tw_te = fri_recon.sort_values("Timestamp")
    report["time_wise"] = _save_partition(
        "time_wise", tw_tr, tw_va, tw_te,
        extra_meta={
            "temporal_gap_hours": round((pd.to_datetime(tw_te["Timestamp"]).min() - pd.to_datetime(tw_va["Timestamp"]).max()).total_seconds() / 3600.0, 2),
            "ip_overlap_tr_te": int(len(set(tw_tr["Src IP"]) & set(tw_te["Src IP"]))),
        },
    )

    # Strict IP-disjoint temporal cohort: Thu scanner 192.168.10.8 + Group A benign IPs -> Fri scanner 172.16.0.1 + Group B benign IPs
    reserved_att = {"192.168.10.8", "172.16.0.1"}
    ben_vol = [ip for ip in fri_recon[fri_recon["label"] == 0]["Src IP"].value_counts().index.tolist() if ip not in reserved_att]
    thu_only_ben = set(thu_recon[thu_recon["label"] == 0]["Src IP"]) - set(ben_vol) - reserved_att
    tv_ben_ips = {ip for i, ip in enumerate(ben_vol) if i % 2 == 0} | thu_only_ben
    te_ben_ips = {ip for i, ip in enumerate(ben_vol) if i % 2 == 1}
    assert len(tv_ben_ips & te_ben_ips) == 0
    thu_ipd = thu_recon[(thu_recon["Src IP"] == "192.168.10.8") | ((thu_recon["label"] == 0) & thu_recon["Src IP"].isin(tv_ben_ips))].sort_values("Timestamp").reset_index(drop=True)
    thu_ipd_ts = pd.to_datetime(thu_ipd["Timestamp"])
    ipd_tr_p = thu_ipd[thu_ipd_ts <= thu_ipd_ts.quantile(0.80)]
    ipd_va_p = thu_ipd[thu_ipd_ts >= thu_ipd_ts.quantile(0.85)]
    ipd_tr = pd.concat([
        ipd_tr_p[ipd_tr_p["label"] == 1].sample(n=min(5000, int((ipd_tr_p["label"] == 1).sum())), random_state=RANDOM_STATE),
        ipd_tr_p[ipd_tr_p["label"] == 0].sample(n=min(7000, int((ipd_tr_p["label"] == 0).sum())), random_state=RANDOM_STATE),
    ]).sort_values("Timestamp")
    ipd_va = pd.concat([
        ipd_va_p[ipd_va_p["label"] == 1].sample(n=min(1000, int((ipd_va_p["label"] == 1).sum())), random_state=RANDOM_STATE),
        ipd_va_p[ipd_va_p["label"] == 0].sample(n=min(2000, int((ipd_va_p["label"] == 0).sum())), random_state=RANDOM_STATE),
    ]).sort_values("Timestamp")
    ipd_te = fri_recon[(fri_recon["Src IP"] == "172.16.0.1") | ((fri_recon["label"] == 0) & fri_recon["Src IP"].isin(te_ben_ips))].sort_values("Timestamp")
    assert len((set(ipd_tr["Src IP"]) | set(ipd_va["Src IP"])) & set(ipd_te["Src IP"])) == 0
    report["time_wise_ip_disjoint"] = _save_partition(
        "time_wise_ip_disjoint", ipd_tr, ipd_va, ipd_te,
        extra_meta={"ip_overlap_tr_te": 0, "ip_counts": {"train_ips": int(ipd_tr["Src IP"].nunique()), "val_ips": int(ipd_va["Src IP"].nunique()), "test_ips": int(ipd_te["Src IP"].nunique())}},
    )

    # --- B. Host-Wise Cohorts (Natural Unbalanced vs Balanced IP-Capped) ---
    gss = GroupShuffleSplit(n_splits=1, test_size=0.25, random_state=RANDOM_STATE)
    trva_i, te_i = next(gss.split(ton_recon, ton_recon["label"].values, groups=ton_recon["IPV4_SRC_ADDR"]))
    ton_trva, ton_te = ton_recon.iloc[trva_i].reset_index(drop=True), ton_recon.iloc[te_i].reset_index(drop=True)
    gss_va = GroupShuffleSplit(n_splits=1, test_size=0.20, random_state=RANDOM_STATE)
    tr_i, va_i = next(gss_va.split(ton_trva, ton_trva["label"].values, groups=ton_trva["IPV4_SRC_ADDR"]))
    hw_tr_p, hw_va_p = ton_trva.iloc[tr_i], ton_trva.iloc[va_i]
    hw_tr = pd.concat([
        hw_tr_p[hw_tr_p["label"] == 1].sample(n=min(6000, int((hw_tr_p["label"] == 1).sum())), random_state=RANDOM_STATE),
        hw_tr_p[hw_tr_p["label"] == 0].sample(n=min(6000, int((hw_tr_p["label"] == 0).sum())), random_state=RANDOM_STATE),
    ]).sample(frac=1.0, random_state=RANDOM_STATE)
    hw_va = pd.concat([
        hw_va_p[hw_va_p["label"] == 1].sample(n=min(1250, int((hw_va_p["label"] == 1).sum())), random_state=RANDOM_STATE),
        hw_va_p[hw_va_p["label"] == 0].sample(n=min(1250, int((hw_va_p["label"] == 0).sum())), random_state=RANDOM_STATE),
    ]).sample(frac=1.0, random_state=RANDOM_STATE)
    report["host_wise"] = _save_partition(
        "host_wise", hw_tr, hw_va, ton_te,
        extra_meta={"ip_counts": {"train_ips": int(hw_tr["IPV4_SRC_ADDR"].nunique()), "val_ips": int(hw_va["IPV4_SRC_ADDR"].nunique()), "test_ips": int(ton_te["IPV4_SRC_ADDR"].nunique()), "overlap": 0}},
    )

    hwb_tr, hwb_va, hwb_te, hwb_meta = _balanced_group_split_ton(ton_rec_pool, train_cap=600, test_cap=300, seed=RANDOM_STATE)
    report["host_wise_balanced"] = _save_partition("host_wise_balanced", hwb_tr, hwb_va, hwb_te, extra_meta=hwb_meta)

    # --- C. Pairwise Cross-Dataset Recon Cohorts (6) ---
    report["unsw_to_cic"] = _save_partition("unsw_to_cic", u_rec_tr, u_rec_va, fri_recon)
    report["cic_to_unsw"] = _save_partition("cic_to_unsw", c17_rec_tr, c17_rec_va, unsw_recon)
    report["unsw_to_ton"] = _save_partition("unsw_to_ton", u_rec_tr, u_rec_va, ton_recon)
    report["cic_to_ton"] = _save_partition("cic_to_ton", c17_rec_tr, c17_rec_va, ton_recon)
    report["cic17_to_cic18"] = _save_partition("cic17_to_cic18", c17_rec_tr, c17_rec_va, c18_recon)
    report["unsw_to_cic18"] = _save_partition("unsw_to_cic18", u_rec_tr, u_rec_va, c18_recon)

    # --- D. Leave-One-Dataset-Out Multi-Source Recon Cohorts (4) ---
    lodo_pools = {
        "cic17": (c17_rec_tr, c17_rec_va, fri_recon),
        "unsw": (u_rec_tr, u_rec_va, unsw_recon),
        "ton": (ton_rec_tr, ton_rec_va, ton_recon),
        "cic18": (c18_rec_tr, c18_rec_va, c18_recon),
    }
    for target_name in ["cic17", "unsw", "ton", "cic18"]:
        src_keys = [k for k in lodo_pools if k != target_name]
        tr_parts = [lodo_pools[k][0].sample(n=4000, random_state=RANDOM_STATE) for k in src_keys]
        va_parts = [lodo_pools[k][1].sample(n=1000, random_state=RANDOM_STATE) for k in src_keys]
        tr_lodo = pd.concat(tr_parts, ignore_index=True).sample(frac=1.0, random_state=RANDOM_STATE)
        va_lodo = pd.concat(va_parts, ignore_index=True).sample(frac=1.0, random_state=RANDOM_STATE)
        report[f"lodo_to_{target_name}"] = _save_partition(f"lodo_to_{target_name}", tr_lodo, va_lodo, lodo_pools[target_name][2])

    # --- E. DoS / DDoS Parity Cohorts (8) ---
    u_dos_tr, u_dos_va = _strat_sample_tv(unsw_dos, 10000, 2000, RANDOM_STATE)
    c17_dos_tr, c17_dos_va = _bal_sample_tv(wed_dos, 5000, 5000, 1000, 1000, RANDOM_STATE)
    c17_dos_te = pd.concat([
        wed_dos[wed_dos["label"] == 1].sample(n=30000, random_state=RANDOM_STATE),
        wed_dos[wed_dos["label"] == 0].sample(n=60000, random_state=RANDOM_STATE),
    ]).sample(frac=1.0, random_state=RANDOM_STATE)
    fri_ddos_te = pd.concat([
        fri_ddos[fri_ddos["label"] == 1].sample(n=40000, random_state=RANDOM_STATE),
        fri_ddos[fri_ddos["label"] == 0].sample(n=60000, random_state=RANDOM_STATE),
    ]).sort_values("Timestamp")
    dhwb_tr, dhwb_va, dhwb_te, dhwb_meta = _balanced_group_split_ton(ton_dos_pool, train_cap=600, test_cap=300, seed=RANDOM_STATE)

    report["dos_time_wise"] = _save_partition("dos_time_wise", c17_dos_tr, c17_dos_va, fri_ddos_te)
    report["dos_host_wise_balanced"] = _save_partition("dos_host_wise_balanced", dhwb_tr, dhwb_va, dhwb_te, extra_meta=dhwb_meta)
    report["dos_unsw_to_cic"] = _save_partition("dos_unsw_to_cic", u_dos_tr, u_dos_va, c17_dos_te)
    report["dos_cic_to_unsw"] = _save_partition("dos_cic_to_unsw", c17_dos_tr, c17_dos_va, unsw_dos)
    report["dos_unsw_to_ton"] = _save_partition("dos_unsw_to_ton", u_dos_tr, u_dos_va, ton_dos)
    report["dos_cic_to_ton"] = _save_partition("dos_cic_to_ton", c17_dos_tr, c17_dos_va, ton_dos)
    report["dos_cic17_to_cic18"] = _save_partition("dos_cic17_to_cic18", c17_dos_tr, c17_dos_va, c18_dos)
    report["dos_unsw_to_cic18"] = _save_partition("dos_unsw_to_cic18", u_dos_tr, u_dos_va, c18_dos)

    return report
