"""Dataset loaders for raw public archives, derived mapped Parquets, and Q1 split partitions."""

from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
MAPPED_DIR = DATA_DIR / "mapped"
SYNTHETIC_DIR = DATA_DIR / "synthetic"
SPLITS_DIR = ROOT / "splits"


def load_cic_improved_day(day: str, usecols: list[str] | None = None) -> pd.DataFrame:
    """Load an Engelen et al. / Liu et al. cleaned CICIDS2017_improved CSV day."""
    path = RAW_DIR / "cicids2017_improved" / f"{day}.csv"
    if not path.exists():
        raise FileNotFoundError(
            f"Missing {path}. Download CICIDS2017_improved.zip into data/raw/cicids2017_improved/."
        )
    return pd.read_csv(path, usecols=usecols, low_memory=False)


def load_cic2018_day(filename: str, usecols: list[str] | None = None) -> pd.DataFrame:
    """Load a CSE-CIC-IDS2018 CSV day from data/raw/cse-cic-ids2018/."""
    path = RAW_DIR / "cse-cic-ids2018" / filename
    if not path.exists():
        raise FileNotFoundError(
            f"Missing {path}. Download CSE-CIC-IDS2018 CSV into data/raw/cse-cic-ids2018/."
        )
    return pd.read_csv(path, usecols=usecols, low_memory=False)


def load_unsw_full() -> pd.DataFrame:
    """Load combined UNSW_NB15_training-set.csv + UNSW_NB15_testing-set.csv."""
    base = RAW_DIR / "unsw-nb15" / "UNSW-NB15"
    tr_p = base / "UNSW_NB15_training-set.csv"
    te_p = base / "UNSW_NB15_testing-set.csv"
    if not tr_p.exists() or not te_p.exists():
        raise FileNotFoundError(
            f"Missing UNSW CSVs in {base}. See README.md for download instructions."
        )
    return pd.concat([pd.read_csv(tr_p), pd.read_csv(te_p)], ignore_index=True)


def load_ton_iot_raw(usecols: list[str] | None = None) -> pd.DataFrame:
    """Load NF-ToN-IoT-v2-test.csv from data/raw/nf-ton-iot-v2/."""
    path = RAW_DIR / "nf-ton-iot-v2" / "NF-ToN-IoT-v2-test.csv"
    if not path.exists():
        raise FileNotFoundError(
            f"Missing {path}. Download from HuggingFace Nora9029/NF-ToN-IoT-v2."
        )
    return pd.read_csv(path, usecols=usecols, low_memory=False)


def load_hikari_year(year: int = 2021, usecols: list[str] | None = None) -> pd.DataFrame:
    """Load ALLFLOWMETER_HIKARI2021.csv or ALLFLOWMETER_HIKARI2022.csv from data/external/hikari/."""
    fn = f"ALLFLOWMETER_HIKARI{year}.csv"
    path = DATA_DIR / "external" / "hikari" / fn
    if not path.exists():
        raise FileNotFoundError(
            f"Missing {path}. Download HIKARI-2021/2022 CSVs from Zenodo (DOI: 10.5281/zenodo.6463389)."
        )
    return pd.read_csv(path, usecols=usecols, low_memory=False)


def load_mapped(name: str) -> pd.DataFrame:
    """Load a canonical mapped Parquet table from data/mapped/."""
    path = MAPPED_DIR / f"{name}.parquet"
    if not path.exists():
        raise FileNotFoundError(f"Missing mapped Parquet: {path}. Run experiments/00_build_splits.py first.")
    return pd.read_parquet(path)


def load_split(strategy: str, part: str, splits_dir: Path = SPLITS_DIR) -> pd.DataFrame:
    """Load train, val, or test Parquet partition for a given evaluation strategy."""
    path = splits_dir / strategy / f"{part}.parquet"
    if not path.exists():
        raise FileNotFoundError(f"Split file missing: {path}")
    return pd.read_parquet(path)
