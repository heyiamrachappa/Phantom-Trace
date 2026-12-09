"""Split builders, deterministic row-ID exports, and duplicate/leakage auditing."""

import json
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.utils import shuffle

from .features import FEATURES_11, FEATURES_20
from .loaders import (
    SPLITS_DIR,
    load_mapped_cic,
    load_mapped_unsw,
    load_synthetic_corpus,
)

META_COLS = ["label", "dataset_source", "attack_type"]
SAVE_COLS = FEATURES_20 + META_COLS
RANDOM_STATE = 42


def split_stats(df: pd.DataFrame) -> dict:
    """Compute sample size, class balance, and feature-vector duplicate statistics."""
    n = int(len(df))
    n_benign = int((df["label"] == 0).sum())
    n_recon = int((df["label"] == 1).sum())
    n_dup = int(df[FEATURES_20].duplicated().sum()) if n > 0 else 0
    n_null = int(df[FEATURES_20].isnull().sum().sum())
    sources = df["dataset_source"].value_counts().to_dict() if "dataset_source" in df.columns else {}
    return {
        "total": n,
        "benign": n_benign,
        "recon": n_recon,
        "prevalence": round(n_recon / n, 4) if n > 0 else 0.0,
        "duplicate_feature_rows": n_dup,
        "missing_values": n_null,
        "dataset_sources": {str(k): int(v) for k, v in sources.items()},
    }


def _verify_split(split_name: str, train: pd.DataFrame, val: pd.DataFrame, test: pd.DataFrame) -> None:
    for name, df in [("train", train), ("val", val), ("test", test)]:
        if (df["label"] == 0).sum() == 0 or (df["label"] == 1).sum() == 0:
            raise ValueError(f"Split verification failed for {split_name}/{name}: missing class.")


def _save_split(strategy: str, train: pd.DataFrame, val: pd.DataFrame, test: pd.DataFrame, out_dir: Path) -> None:
    strat_dir = out_dir / strategy
    strat_dir.mkdir(parents=True, exist_ok=True)
    for part_name, df in [("train", train), ("val", val), ("test", test)]:
        cols_to_save = [c for c in SAVE_COLS if c in df.columns]
        df[cols_to_save].reset_index(drop=True).to_parquet(strat_dir / f"{part_name}.parquet", index=False)
        id_df = df[["source_corpus", "source_row_id", "label"]].reset_index(drop=True)
        id_df.to_csv(strat_dir / f"{part_name}_ids.csv", index=False)


def build_all_splits(out_dir: Path = SPLITS_DIR, random_state: int = RANDOM_STATE) -> dict:
    """Build and save all five evaluation partitions alongside source row-ID mappings."""
    syn = load_synthetic_corpus().copy()
    syn["source_corpus"] = "synthetic_raw_features"
    syn["source_row_id"] = np.arange(len(syn))

    cic = load_mapped_cic().copy()
    cic["source_corpus"] = "cic_mapped"
    cic["source_row_id"] = np.arange(len(cic))

    unsw = load_mapped_unsw().copy()
    unsw["source_corpus"] = "unsw_mapped"
    unsw["source_row_id"] = np.arange(len(unsw))

    report = {}

    # Shared CIC test partition (all 158,930 PortScan + 10,000 Benign)
    cic_recon = cic[cic["label"] == 1]
    cic_benign = cic[cic["label"] == 0].sample(n=min(10000, int((cic["label"] == 0).sum())), random_state=random_state)
    cic_test = shuffle(pd.concat([cic_recon, cic_benign]), random_state=random_state)

    # 1. unsw_to_cic
    comb_unsw = shuffle(pd.concat([syn, unsw]).reset_index(drop=True), random_state=random_state)
    u2c_train, u2c_tmp = train_test_split(comb_unsw, test_size=0.20, stratify=comb_unsw["label"], random_state=random_state)
    u2c_val, _ = train_test_split(u2c_tmp, test_size=0.50, stratify=u2c_tmp["label"], random_state=random_state)
    _verify_split("unsw_to_cic", u2c_train, u2c_val, cic_test)
    _save_split("unsw_to_cic", u2c_train, u2c_val, cic_test, out_dir)
    report["unsw_to_cic"] = {
        "train": split_stats(u2c_train),
        "val": split_stats(u2c_val),
        "test": split_stats(cic_test),
    }

    # 2. cic_to_unsw
    cic_sample = shuffle(
        pd.concat([
            cic[cic["label"] == 1].sample(n=min(3000, int((cic["label"] == 1).sum())), random_state=random_state),
            cic[cic["label"] == 0].sample(n=min(3000, int((cic["label"] == 0).sum())), random_state=random_state),
        ]),
        random_state=random_state,
    )
    c2u_comb = pd.concat([syn, cic_sample]).reset_index(drop=True)
    c2u_train, c2u_val = train_test_split(c2u_comb, test_size=0.15, stratify=c2u_comb["label"], random_state=random_state)
    c2u_test = shuffle(unsw, random_state=random_state)
    _verify_split("cic_to_unsw", c2u_train, c2u_val, c2u_test)
    _save_split("cic_to_unsw", c2u_train, c2u_val, c2u_test, out_dir)
    report["cic_to_unsw"] = {
        "train": split_stats(c2u_train),
        "val": split_stats(c2u_val),
        "test": split_stats(c2u_test),
    }

    # 3. pcap_wise
    syn_train, syn_val = train_test_split(syn, test_size=0.15, stratify=syn["label"], random_state=random_state)
    _verify_split("pcap_wise", syn_train, syn_val, cic_test)
    _save_split("pcap_wise", syn_train, syn_val, cic_test, out_dir)
    report["pcap_wise"] = {
        "train": split_stats(syn_train),
        "val": split_stats(syn_val),
        "test": split_stats(cic_test),
    }

    # 4. time_wise (70/10/20 slice on 102 synthetic + 10,000 CIC Friday sample matching original artifact)
    cic_sample_time = shuffle(
        pd.concat([
            cic[cic["label"] == 1].sample(n=min(5000, int((cic["label"] == 1).sum())), random_state=random_state),
            cic[cic["label"] == 0].sample(n=min(5000, int((cic["label"] == 0).sum())), random_state=random_state),
        ]),
        random_state=random_state,
    )
    comb_time = pd.concat([syn, cic_sample_time]).reset_index(drop=True)
    n = len(comb_time)
    n_train = int(n * 0.70)
    n_val = int(n * 0.10)
    tw_train = comb_time.iloc[:n_train]
    tw_val = comb_time.iloc[n_train:n_train + n_val]
    tw_test = comb_time.iloc[n_train + n_val:]
    _verify_split("time_wise", tw_train, tw_val, tw_test)
    _save_split("time_wise", tw_train, tw_val, tw_test, out_dir)
    report["time_wise"] = {
        "train": split_stats(tw_train),
        "val": split_stats(tw_val),
        "test": split_stats(tw_test),
    }

    # 5. host_wise
    test_ips = ["10.0.0.51", "192.168.1.5"]
    hw_test = syn[syn["src_ip"].isin(test_ips)].reset_index(drop=True)
    hw_tv = syn[~syn["src_ip"].isin(test_ips)].reset_index(drop=True)
    hw_train, hw_val = train_test_split(hw_tv, test_size=0.20, stratify=hw_tv["label"], random_state=random_state)
    _verify_split("host_wise", hw_train, hw_val, hw_test)
    _save_split("host_wise", hw_train, hw_val, hw_test, out_dir)
    report["host_wise"] = {
        "train": split_stats(hw_train),
        "val": split_stats(hw_val),
        "test": split_stats(hw_test),
    }

    return report


def limit_duplicates(df: pd.DataFrame, subset_cols: list[str], max_duplicates: int | None) -> pd.DataFrame:
    """Cap duplicate occurrences of each exact feature tuple in `subset_cols`."""
    if max_duplicates is None:
        return df.copy()
    return df.groupby(subset_cols, sort=False).head(max_duplicates).reset_index(drop=True)


def audit_duplicates_and_leakage(
    train_df: pd.DataFrame,
    test_df: pd.DataFrame,
    features: list[str] = FEATURES_11,
) -> dict:
    """Measure exact within-split duplicates and train->test feature-vector overlap."""
    train_n = int(len(train_df))
    test_n = int(len(test_df))
    train_dup = int(train_df[features].duplicated().sum())
    test_dup = int(test_df[features].duplicated().sum())

    train_tuples = set(map(tuple, train_df[features].values.tolist()))
    test_tuples = [tuple(row) for row in test_df[features].values.tolist()]
    overlap_mask = np.array([t in train_tuples for t in test_tuples], dtype=bool)
    n_overlap = int(overlap_mask.sum())
    n_clean = int((~overlap_mask).sum())

    y_test = test_df["label"].values
    overlap_attacks = int((y_test[overlap_mask] == 1).sum()) if n_overlap > 0 else 0
    clean_attacks = int((y_test[~overlap_mask] == 1).sum()) if n_clean > 0 else 0

    return {
        "train_n": train_n,
        "train_dup": train_dup,
        "train_dup_pct": round(100.0 * train_dup / train_n, 2) if train_n else 0.0,
        "test_n": test_n,
        "test_dup": test_dup,
        "test_dup_pct": round(100.0 * test_dup / test_n, 2) if test_n else 0.0,
        "test_rows_in_train": n_overlap,
        "leakage_pct": round(100.0 * n_overlap / test_n, 2) if test_n else 0.0,
        "overlap_attacks": overlap_attacks,
        "clean_rows": n_clean,
        "clean_attacks": clean_attacks,
        "clean_mask": overlap_mask,
    }
