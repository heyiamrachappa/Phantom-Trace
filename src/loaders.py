"""Dataset loaders for mapped corpora, raw source ingestion, and split partitions."""

from pathlib import Path
import pandas as pd

from .features import FEATURES_20, map_cic_friday, map_unsw_nb15, map_ton_iot

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
MAPPED_DIR = DATA_DIR / "mapped"
SYNTHETIC_DIR = DATA_DIR / "synthetic"
SPLITS_DIR = ROOT / "splits"

UNSW_RAW_COLS = [
    "srcip", "sport", "dstip", "dsport", "proto", "state", "dur", "sbytes", "dbytes",
    "sttl", "dttl", "sloss", "dloss", "service", "sload", "dload", "spkts", "dpkts",
    "swin", "dwin", "stcpb", "dtcpb", "smeansz", "dmeansz", "trans_depth", "res_bdy_len",
    "sjit", "djit", "stime", "ltime", "sintpkt", "dintpkt", "tcprtt", "synack", "ackdat",
    "is_sm_ips_ports", "ct_state_ttl", "ct_flw_http_mthd", "is_ftp_login", "ct_ftp_cmd",
    "ct_srv_src", "ct_srv_dst", "ct_dst_ltm", "ct_src_ltm", "ct_src_dport_ltm",
    "ct_dst_sport_ltm", "ct_dst_src_ltm", "attack_cat", "label",
]


def load_synthetic_corpus() -> pd.DataFrame:
    """Load the 102-flow synthetic corpus table (`data/synthetic/raw_features.csv`)."""
    csv_path = SYNTHETIC_DIR / "raw_features.csv"
    df = pd.read_csv(csv_path)
    for col in FEATURES_20:
        if col not in df.columns:
            df[col] = 0.0
    if "dataset_source" not in df.columns:
        df["dataset_source"] = "synthetic"
    if "attack_type" not in df.columns:
        if "pcap_filename" in df.columns:
            df["attack_type"] = df["pcap_filename"].astype(str).str.replace(".pcap", "", regex=False)
        else:
            df["attack_type"] = "synthetic"
    return df


def load_mapped_cic() -> pd.DataFrame:
    """Load canonical mapped CIC-IDS-2017 Friday PortScan dataset, building from raw if needed."""
    mapped_path = MAPPED_DIR / "cic_mapped.parquet"
    if mapped_path.exists():
        df = pd.read_parquet(mapped_path)
    else:
        raw_pq = RAW_DIR / "cic-ids-2017" / "Friday-WorkingHours-Afternoon-PortScan.pcap_ISCX.csv.parquet"
        raw_csv = RAW_DIR / "cic-ids-2017" / "Friday-WorkingHours-Afternoon-PortScan.pcap_ISCX.csv"
        if raw_pq.exists():
            df = map_cic_friday(pd.read_parquet(raw_pq))
        elif raw_csv.exists():
            df = map_cic_friday(pd.read_csv(raw_csv, low_memory=False))
        else:
            raise FileNotFoundError(
                f"Neither mapped file ({mapped_path}) nor raw CIC-IDS-2017 file "
                f"({raw_pq} or {raw_csv}) was found. See README.md for download instructions."
            )
    if "dataset_source" not in df.columns:
        df["dataset_source"] = "cic_ids_2017_friday_portscan"
    return df


def load_mapped_unsw(random_state: int = 42) -> pd.DataFrame:
    """Load canonical mapped UNSW-NB15 Reconnaissance+Benign subset, building from raw if needed."""
    mapped_path = MAPPED_DIR / "unsw_mapped.parquet"
    if mapped_path.exists():
        df = pd.read_parquet(mapped_path)
    else:
        raw_csv = RAW_DIR / "unsw-nb15" / "UNSW-NB15_1.csv"
        if not raw_csv.exists():
            raise FileNotFoundError(
                f"Neither mapped file ({mapped_path}) nor raw {raw_csv} was found. "
                "See README.md for download instructions."
            )
        raw_df = pd.read_csv(raw_csv, header=None, names=UNSW_RAW_COLS, low_memory=False)
        df = map_unsw_nb15(raw_df, random_state=random_state)
    if "dataset_source" not in df.columns:
        df["dataset_source"] = "unsw_nb15"
    return df


def load_mapped_ton_iot() -> pd.DataFrame:
    """Load canonical mapped NF-ToN-IoT-v2 dataset, or stream via HuggingFace if absent."""
    mapped_path = MAPPED_DIR / "ton_iot_mapped.parquet"
    if mapped_path.exists():
        return pd.read_parquet(mapped_path)

    raw_csv = RAW_DIR / "nf-ton-iot-v2" / "NF-ToN-IoT-v2.csv"
    if raw_csv.exists():
        raw_df = pd.read_csv(raw_csv, nrows=200000, low_memory=False)
        return map_ton_iot(raw_df)

    try:
        from datasets import load_dataset
    except ImportError as exc:
        raise FileNotFoundError(
            f"{mapped_path} not found and `datasets` package unavailable for HuggingFace fetch. "
            "See README.md for NF-ToN-IoT-v2 download details."
        ) from exc

    ds = load_dataset("Nora9029/NF-ToN-IoT-v2", split="train[:200000]")
    return map_ton_iot(ds.to_pandas())


def load_split(strategy: str, split_name: str, splits_dir: Path = SPLITS_DIR) -> pd.DataFrame:
    """Load train, val, or test parquet partition for a given evaluation strategy."""
    path = splits_dir / strategy / f"{split_name}.parquet"
    if not path.exists():
        raise FileNotFoundError(f"Split file missing: {path}")
    return pd.read_parquet(path)
