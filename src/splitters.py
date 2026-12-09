"""Q1 split constructors (cross-corpus, multi-day temporal with gap, public IP-disjoint, DoS, raw vs cleaned)."""

import subprocess
import io
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.model_selection import GroupShuffleSplit, train_test_split

from .features import FEATURES_11, FEATURES_20, map_cic_df, map_ton_iot_df, map_unsw_df
from .loaders import MAPPED_DIR, SPLITS_DIR, load_cic_improved_day, load_ton_iot_raw, load_unsw_full

RANDOM_STATE = 42
SAVE_META = ["label", "dataset_source", "attack_type"]


def _save_partition(name: str, tr: pd.DataFrame, va: pd.DataFrame, te: pd.DataFrame, out_dir: Path = SPLITS_DIR) -> dict:
    d = out_dir / name
    d.mkdir(parents=True, exist_ok=True)
    cols = [c for c in (FEATURES_11 + SAVE_META) if c in tr.columns]
    info = {}
    for pname, df in [("train", tr), ("val", va), ("test", te)]:
        if (df["label"] == 0).sum() == 0 or (df["label"] == 1).sum() == 0:
            raise ValueError(f"Split {name}/{pname} missing one class!")
        df[cols].reset_index(drop=True).to_parquet(d / f"{pname}.parquet", index=False)
        id_cols = [c for c in ["source_corpus", "source_row_id", "Timestamp", "Src IP", "IPV4_SRC_ADDR", "label"] if c in df.columns]
        if id_cols:
            df[id_cols].reset_index(drop=True).to_parquet(
                d / f"{pname}_ids.parquet", index=False, compression="zstd"
            )
        n = int(len(df))
        pos = int((df["label"] == 1).sum())
        info[pname] = {
            "total": n,
            "recon_or_attack": pos,
            "benign": n - pos,
            "prevalence": round(pos / n, 4),
            "dup_pct_11": round(100.0 * float(df[FEATURES_11].duplicated().mean()), 2),
        }
    return info


def build_q1_corpora_and_splits(raw_commit: str = "68df51f") -> dict:
    """Build derived mapped tables (SI units) and all Q1 splits with strict leakage checks."""
    MAPPED_DIR.mkdir(parents=True, exist_ok=True)
    SPLITS_DIR.mkdir(parents=True, exist_ok=True)
    report = {}

    # 1. Load UNSW-NB15 full (training+testing CSVs, zero synthetic mixing!)
    unsw_raw = load_unsw_full()
    unsw_recon = map_unsw_df(unsw_raw, attack_cat_target="Reconnaissance", benign_ratio=2, random_state=RANDOM_STATE, unit_mode="si")
    unsw_recon["source_corpus"] = "unsw_nb15_recon"
    unsw_recon["source_row_id"] = unsw_recon.index
    unsw_recon.to_parquet(MAPPED_DIR / "unsw_recon_si.parquet", index=False)

    unsw_dos = map_unsw_df(unsw_raw, attack_cat_target="DoS", benign_ratio=2, random_state=RANDOM_STATE, unit_mode="si")
    unsw_dos["source_corpus"] = "unsw_nb15_dos"
    unsw_dos["source_row_id"] = unsw_dos.index
    unsw_dos.to_parquet(MAPPED_DIR / "unsw_dos_si.parquet", index=False)

    # 2. Load Engelen et al. Cleaned CICIDS2017_improved (Thursday + Friday Recon, Wednesday DoS)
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

    # Save compact SI mapped Parquets for CIC improved (bounded sample for portability, full test split preserved)
    fri_recon.to_parquet(MAPPED_DIR / "cic_improved_friday_portscan_si.parquet", index=False)

    # 3. Original Raw CIC-IDS-2017 Friday PortScan (for Raw vs Cleaned comparison & legacy unit check)
    raw_blob = subprocess.check_output(
        ["git", "show", f"{raw_commit}:dataset/public/cic-ids-2017/Friday-WorkingHours-Afternoon-PortScan.pcap_ISCX.csv.parquet"]
    )
    cic_orig_df = pd.read_parquet(io.BytesIO(raw_blob))
    cic_orig_si = map_cic_df(cic_orig_df, ["PortScan"], "cic2017_original_fri", unit_mode="si")
    cic_orig_si["source_corpus"] = "cic2017_original_friday"
    cic_orig_si["source_row_id"] = np.arange(len(cic_orig_si))
    cic_orig_si.to_parquet(MAPPED_DIR / "cic_raw_friday_portscan_si.parquet", index=False)

    # 4. Load NF-ToN-IoT-v2 raw test CSV (has IPV4_SRC_ADDR, scanning, dos, ddos, Benign)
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

    # =========================================================================
    # Build Q1 Splits (Pure real corpora, zero synthetic contamination!)
    # =========================================================================

    # Split A: unsw_to_cic (Pure UNSW Recon+Normal [12k train/val] -> Cleaned CIC Friday Portscan [all 447,610])
    # Use 12,000 stratified train+val (10k train / 2k val) for fast exact RBF-SVC while keeping 41k total available
    u_tv, _ = train_test_split(unsw_recon, train_size=12000, stratify=unsw_recon["label"], random_state=RANDOM_STATE)
    u_tr, u_va = train_test_split(u_tv, test_size=2000, stratify=u_tv["label"], random_state=RANDOM_STATE)
    # Full Cleaned Friday Portscan test set (159,066 Portscan + 288,544 BENIGN = 447,610, prev=0.3554)
    report["unsw_to_cic"] = _save_partition("unsw_to_cic", u_tr, u_va, fri_recon)

    # Split B: cic_to_unsw (Cleaned CIC Friday [10k train / 2k val] -> Pure UNSW Recon+Normal [41,961 test])
    c_bal = pd.concat([
        fri_recon[fri_recon["label"] == 1].sample(n=6000, random_state=RANDOM_STATE),
        fri_recon[fri_recon["label"] == 0].sample(n=6000, random_state=RANDOM_STATE),
    ]).sample(frac=1.0, random_state=RANDOM_STATE)
    c_tr, c_va = train_test_split(c_bal, test_size=2000, stratify=c_bal["label"], random_state=RANDOM_STATE)
    report["cic_to_unsw"] = _save_partition("cic_to_unsw", c_tr, c_va, unsw_recon)

    # Split C: time_wise (TRUE multi-day chronological split: Thursday 2017-07-06 -> 22h gap -> Friday 2017-07-07)
    thu_sorted = thu_recon.sort_values("Timestamp").reset_index(drop=True)
    # Stratified sample chronological blocks on Thursday (keep chronological order inside train & val!)
    # Take earliest 85% time window for train (subsampled to 12,000 preserving chronological order for SVM tractability)
    # and latest 15% of Thursday for val (after explicit time gap), then ALL Friday afternoon after 22h gap!
    thu_ts = pd.to_datetime(thu_sorted["Timestamp"])
    cut_80 = thu_ts.quantile(0.80)
    cut_85 = thu_ts.quantile(0.85)  # 5% time gap buffer on Thursday!
    tw_tr_pool = thu_sorted[thu_ts <= cut_80]
    tw_va_pool = thu_sorted[thu_ts >= cut_85]
    # Preserve both classes in train & val while keeping chronological bounds intact
    tw_tr = pd.concat([
        tw_tr_pool[tw_tr_pool["label"] == 1].sample(n=min(5000, int((tw_tr_pool["label"] == 1).sum())), random_state=RANDOM_STATE),
        tw_tr_pool[tw_tr_pool["label"] == 0].sample(n=min(7000, int((tw_tr_pool["label"] == 0).sum())), random_state=RANDOM_STATE),
    ]).sort_values("Timestamp")
    tw_va = pd.concat([
        tw_va_pool[tw_va_pool["label"] == 1].sample(n=min(1000, int((tw_va_pool["label"] == 1).sum())), random_state=RANDOM_STATE),
        tw_va_pool[tw_va_pool["label"] == 0].sample(n=min(2000, int((tw_va_pool["label"] == 0).sum())), random_state=RANDOM_STATE),
    ]).sort_values("Timestamp")
    tw_te = fri_recon.sort_values("Timestamp")
    assert pd.to_datetime(tw_tr["Timestamp"]).max() < pd.to_datetime(tw_va["Timestamp"]).min()
    assert pd.to_datetime(tw_va["Timestamp"]).max() < pd.to_datetime(tw_te["Timestamp"]).min()
    report["time_wise"] = _save_partition("time_wise", tw_tr, tw_va, tw_te)
    report["time_wise"]["temporal_gap_hours"] = round(
        (pd.to_datetime(tw_te["Timestamp"]).min() - pd.to_datetime(tw_va["Timestamp"]).max()).total_seconds() / 3600.0, 2
    )

    # Split D: host_wise (TRUE public IP-disjoint split on NF-ToN-IoT-v2 by IPV4_SRC_ADDR!)
    y_ton = ton_recon["label"].values
    gss = GroupShuffleSplit(n_splits=1, test_size=0.25, random_state=RANDOM_STATE)
    trva_idx, te_idx = next(gss.split(ton_recon, y_ton, groups=ton_recon["IPV4_SRC_ADDR"]))
    ton_trva = ton_recon.iloc[trva_idx].reset_index(drop=True)
    ton_te = ton_recon.iloc[te_idx].reset_index(drop=True)
    gss_va = GroupShuffleSplit(n_splits=1, test_size=0.20, random_state=RANDOM_STATE)
    tr_i, va_i = next(gss_va.split(ton_trva, ton_trva["label"].values, groups=ton_trva["IPV4_SRC_ADDR"]))
    hw_tr_pool = ton_trva.iloc[tr_i]
    hw_va_pool = ton_trva.iloc[va_i]
    # Verify ZERO source-IP overlap across train, val, and test!
    ips_tr = set(hw_tr_pool["IPV4_SRC_ADDR"])
    ips_va = set(hw_va_pool["IPV4_SRC_ADDR"])
    ips_te = set(ton_te["IPV4_SRC_ADDR"])
    assert len(ips_tr & ips_va) == 0 and len(ips_tr & ips_te) == 0 and len(ips_va & ips_te) == 0
    # Stratified sample of 12,000 train / 2,500 val / full disjoint test (all zero IP overlap preserved)
    hw_tr = pd.concat([
        hw_tr_pool[hw_tr_pool["label"] == 1].sample(n=min(6000, int((hw_tr_pool["label"] == 1).sum())), random_state=RANDOM_STATE),
        hw_tr_pool[hw_tr_pool["label"] == 0].sample(n=min(6000, int((hw_tr_pool["label"] == 0).sum())), random_state=RANDOM_STATE),
    ]).sample(frac=1.0, random_state=RANDOM_STATE)
    hw_va = pd.concat([
        hw_va_pool[hw_va_pool["label"] == 1].sample(n=min(1250, int((hw_va_pool["label"] == 1).sum())), random_state=RANDOM_STATE),
        hw_va_pool[hw_va_pool["label"] == 0].sample(n=min(1250, int((hw_va_pool["label"] == 0).sum())), random_state=RANDOM_STATE),
    ]).sample(frac=1.0, random_state=RANDOM_STATE)
    report["host_wise"] = _save_partition("host_wise", hw_tr, hw_va, ton_te)
    report["host_wise"]["ip_counts"] = {"train_ips": len(ips_tr), "val_ips": len(ips_va), "test_ips": len(ips_te), "overlap": 0}

    # Split E & F: Second Attack Family (DoS: UNSW-NB15 DoS <-> CIC Wednesday DoS)
    udos_tv, _ = train_test_split(unsw_dos, train_size=12000, stratify=unsw_dos["label"], random_state=RANDOM_STATE)
    udos_tr, udos_va = train_test_split(udos_tv, test_size=2000, stratify=udos_tv["label"], random_state=RANDOM_STATE)
    cdos_sub = pd.concat([
        wed_dos[wed_dos["label"] == 1].sample(n=30000, random_state=RANDOM_STATE),
        wed_dos[wed_dos["label"] == 0].sample(n=60000, random_state=RANDOM_STATE),
    ]).sample(frac=1.0, random_state=RANDOM_STATE)
    report["dos_unsw_to_cic"] = _save_partition("dos_unsw_to_cic", udos_tr, udos_va, cdos_sub)

    cdos_tr_pool = pd.concat([
        wed_dos[wed_dos["label"] == 1].sample(n=6000, random_state=RANDOM_STATE),
        wed_dos[wed_dos["label"] == 0].sample(n=6000, random_state=RANDOM_STATE),
    ]).sample(frac=1.0, random_state=RANDOM_STATE)
    cdos_tr, cdos_va = train_test_split(cdos_tr_pool, test_size=2000, stratify=cdos_tr_pool["label"], random_state=RANDOM_STATE)
    report["dos_cic_to_unsw"] = _save_partition("dos_cic_to_unsw", cdos_tr, cdos_va, unsw_dos)

    return report
