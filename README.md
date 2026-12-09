# PhantomTrace

**PhantomTrace: A Reproducible Cross-Dataset, Multi-Day Temporal, and Host-Disjoint Evaluation Benchmark for Machine Learning-Based Network Intrusion Detection**

PhantomTrace audits seven model families (**Random Forest**, **XGBoost**, **LightGBM**, **CatBoost**, **single-fit RBF SVM + validation Platt**, **Isolation Forest**, and **MLP**) across unit-corrected common-support (`5_core`) and full 11-feature SI (`11_si`) schemas, five random seeds (`42, 7, 13, 99, 2024`), multi-day chronological evaluation (`time_wise`, 15.93 h overnight gap), zero-IP-overlap evaluation (`host_wise`), bidirectional cross-corpus transfer (`UNSW-NB15 ↔ Engelen Cleaned CIC-IDS-2017 ↔ NF-ToN-IoT-v2`), operational low-prevalence testing (`1%, 5%, 10%`), strictly unsupervised domain adaptation (**Quantile Alignment**, **CORAL**), and a second attack family (**DoS / DDoS**).

---

## Repository Structure

```text
Phantom-Trace/
├── tool/                  # Legacy real-time Streamlit/Scapy live capture & forensic UI
├── src/                   # Unified Q1 benchmark library
│   ├── features.py        # 5_core common-support & 11_si schemas, SI conversion, Quantile & CORAL aligners
│   ├── loaders.py         # Engelen CIC-IDS-2017, UNSW-NB15, NF-ToN-IoT-v2, and split Parquet loaders
│   ├── splitters.py       # Multi-day chronological, IP-disjoint, cross-corpus, and DoS split builders
│   ├── models.py          # Unified 7-model training, validation Platt/F1 tuning, parallel SVM scoring
│   └── metrics.py         # MCC, BA, FPR, Alerts/10k, P@1000, exact threshold scan, 1000x Bootstrap CIs, Holm-McNemar, W1/KS
├── experiments/           # Runnable Q1 experimental suite
│   ├── 00_build_q1_splits.py
│   ├── 01_primary_benchmark.py
│   ├── 02_operational_prevalence.py
│   ├── 03_ablation_and_cleaning.py
│   ├── 04_calibration_and_adaptation.py
│   ├── 05_second_attack_dos.py
│   ├── 06_statistics_and_shift.py
│   ├── 07_importance.py
│   └── run_all.py
├── splits/                # Exact Parquet train/val/test splits + zstd-compressed metadata IDs
├── data/
│   ├── mapped/            # Derived canonical feature Parquets (no raw public CSVs committed)
│   └── synthetic/         # Legacy 9-PCAP (102-flow) diagnostic synthetic scan corpus
├── results/               # Aggregated Q1 metrics JSONs, predictions, regenerated tables & 300 DPI PNGs
├── scripts/
│   └── make_tables.py     # Regenerates all 13 CSV/MD tables and 5 300 DPI figures solely from results/
├── Dockerfile             # Reproducible container environment
├── .zenodo.json           # Zenodo archival metadata
├── CITATION.cff
├── LICENSE
└── requirements.txt       # Pinned Python 3.14/3.12 dependencies
```

---

## Installation

Python 3.11+ (tested on Python 3.14.4, Ubuntu Linux) or Docker:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

Docker build and table regeneration:

```bash
docker build -t phantomtrace:q1 .
docker run --rm -v "$PWD/results:/workspace/results" phantomtrace:q1
```

To run the practitioner Streamlit/Scapy live inspection tool inside `tool/`:

```bash
cd tool
streamlit run app.py
```

---

## Datasets & Download Links

Raw public datasets are **not** redistributed (`data/raw/` is gitignored). To rebuild mapped feature tables from raw captures, download:

| Corpus | Provider / URL | Expected Local Directory |
| :--- | :--- | :--- |
| **Cleaned CIC-IDS-2017** (Engelen et al., 5 days w/ timestamps & `Src IP`) | Distrinet KU Leuven / Zenodo Improved CICIDS2017 | `data/raw/cicids2017_improved/{thursday,friday,wednesday}.csv` |
| **Original CIC-IDS-2017** (Raw Friday PortScan for comparison) | [UNB CIC-IDS-2017](https://www.unb.ca/cic/datasets/ids-2017.html) | `data/raw/cic-ids-2017/Friday-WorkingHours-Afternoon-PortScan.pcap_ISCX.csv` |
| **UNSW-NB15** (`training-set.csv`, `testing-set.csv`) | [UNSW-NB15 Dataset](https://research.unsw.edu.au/projects/unsw-nb15-dataset) | `data/raw/unsw-nb15/UNSW-NB15/` |
| **NF-ToN-IoT-v2** (`IPV4_SRC_ADDR`, `scanning`, `dos`, `ddos`, `Benign`) | [UQ NFFDatasets](https://staff.itee.uq.edu.au/marius/NFFDatasets/) | `data/raw/nf-ton-iot-v2/NF-ToN-IoT-v2-test.csv` |

Derived feature Parquets (`data/mapped/`) and materialized split Partitions (`splits/`) are included so every benchmark script and `scripts/make_tables.py` executes cleanly immediately after cloning.

---

## Reproducing All Q1 Tables & Figures

To regenerate all 13 paper tables (`results/tables/table_*.csv`, `results/tables/PAPER_TABLES.md`) and 5 300 DPI PNG figures (`results/figures/fig*.png`) directly from included `results/`:

```bash
python scripts/make_tables.py
```

To re-run the entire Q1 experimental suite from scratch (~20 min on 16-thread CPU):

```bash
python experiments/run_all.py
python scripts/make_tables.py
```

Or execute individual Q1 modules:

```bash
python experiments/00_build_q1_splits.py           # Chronological, IP-disjoint, cross-corpus & DoS splits
python experiments/01_primary_benchmark.py         # 7 models x 6 strategies x 2 schemas x 5 seeds (~8 min)
python experiments/02_operational_prevalence.py    # 1%, 5%, 10% prevalence FPR & Alerts/10k audit (~2 min)
python experiments/03_ablation_and_cleaning.py     # Unit-mismatch, Raw vs Cleaned CIC, Dedup & Controlled Prev (~6 min)
python experiments/04_calibration_and_adaptation.py # Platt, Isotonic, Prev-Adj, Quantile & CORAL (~4 min)
python experiments/05_second_attack_dos.py         # DoS/DDoS cross-dataset validation (~1.5 min)
python experiments/06_statistics_and_shift.py      # 1,000x Bootstrap CIs, Holm-McNemar, W1/KS collapse diagnostics (~35 s)
python experiments/07_importance.py                # Permutation ROC-AUC drop & normalized tree gain
```

---

## Artifact Mapping

| Artifact / Output File | Script | Paper Tables / Figures |
| :--- | :--- | :--- |
| `results/q1_splits_report.json` | `00_build_q1_splits.py` | Table 1, Table 2 |
| `results/metrics/primary_benchmark.json` | `01_primary_benchmark.py` | Table 3, Table 4, Fig 2 |
| `results/metrics/operational_prevalence.json` | `02_operational_prevalence.py` | Table 5, Fig 3 |
| `results/ablation/unit_cleaning_dedup.json` | `03_ablation_and_cleaning.py` | Table 6, Table 7, Fig 5b |
| `results/calibration/q1_calibration_adaptation.json` | `04_calibration_and_adaptation.py` | Table 8, Table 9, Fig 4b |
| `results/metrics/dos_cross_dataset.json` | `05_second_attack_dos.py` | Table 10, Fig 5a |
| `results/metrics/q1_statistics_and_shift.json` | `06_statistics_and_shift.py` | Table 11, Table 12, Fig 4a |
| `results/shap/q1_importance.json` | `07_importance.py` | Table 13 |
