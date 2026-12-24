# PhantomTrace

**PhantomTrace: Unlabeled Shift-Risk Prediction, Cluster-Aware Auditing, and Inductive Domain Adaptation for Network Intrusion Detection**

PhantomTrace audits **9 model families** (**Random Forest**, **XGBoost**, **LightGBM**, **CatBoost**, **deterministic RBF SVM + validation L-BFGS Platt**, **Isolation Forest**, **MLP**, **Benign Autoencoder**, and **FT-Transformer**) across unit-corrected common-support (`5_core`) and full 11-feature SI (`11_si`) schemas, **10 random seeds** (`42, 7, 13, 99, 2024, 101, 202, 303, 404, 505`), **28 leakage-audited cohorts** spanning **5 public corpora** (**Cleaned & Raw CIC-IDS-2017**, **CSE-CIC-IDS2018**, **UNSW-NB15**, **NF-ToN-IoT-v2**, and Keio University **HIKARI-2021 / HIKARI-2022** encrypted TLS/Zeek captures), stratified IP-cluster bootstraps, split benign/attack IP Wilcoxon tests, 20-draw operational low-prevalence testing (`0.1%–10%`), label-free **PSRI** Leave-One-Target-Domain-Out (`LOTDO`) validation, and strictly target-label-isolated **inductive domain adaptation** (**CORAL**, **CORAL+Q**, **DANN**, **Sinkhorn OT**, **3-Way PSRI Gating**, and **MMD Gating**).

---

## Repository Structure

```text
Phantom-Trace/
├── tool/                  # Legacy real-time Streamlit/Scapy live capture & forensic UI
├── configs/
│   └── benchmark.yaml     # Locked V5 hyperparameters, 10 seeds & PSRI/MMD gate thresholds
├── src/                   # Unified V5 benchmark library
│   ├── features.py        # 5_core & 11_si schemas, SI timing/Timedelta mappers, Quantile & CORAL
│   ├── loaders.py         # CIC-IDS-2017, CSE-CIC-IDS2018, UNSW-NB15, NF-ToN-IoT-v2, HIKARI-21/22
│   ├── splitters.py       # 22 core temporal, IP-balanced, LODO & DoS Parquet split builders
│   ├── models.py          # Locked 9-model training & evaluation helpers
│   ├── metrics.py         # MCC, FPR, Alerts/10k, P@1000, ECE, Brier, stratified cluster CIs, W1/KS
│   ├── psri.py            # Label-free 4-axis PSRI estimator, MMD/C2ST/KS/BBSD baselines & 3-way gate
│   ├── adaptation.py      # Strictly 50/50 inductive CORAL, CORAL+Q, DANN, Sinkhorn OT & gating
│   └── stats.py           # Holm-McNemar, worst-IP tails & split benign/attack IP Wilcoxon tests
├── experiments/           # Runnable V5 experimental suite
│   ├── 00_build_splits.py
│   ├── 01_primary_and_lodo.py
│   ├── 02_operational_and_calib.py
│   ├── 03_ablations_unit_dedup.py
│   ├── 07_v5_hikari_external.py       # 6 Keio HIKARI-2021 / HIKARI-2022 external & 1-yr drift cohorts
│   ├── 04_adaptation_benchmark.py     # 10-cohort 8-adaptor benchmark + 3-way PSRI vs MMD portfolio
│   ├── 05_psri_validation.py          # N=351 obs, N_dir=28 dedup LOTDO, AUSUC & unseen HIKARI test
│   ├── 06_attribution_and_stats.py    # 13-cohort stratified CIs, split Wilcoxon, E8 importance & shift
│   ├── 08_v5_forensic_ablations.py    # CORAL vs +Q decomp, ToN uint32 unwrap & 6-fold LOTDO audit
│   └── run_all.py                     # End-to-end V5 orchestrator
├── splits/                # Exact Parquet train/val/test splits + metadata IDs (28 cohorts)
├── data/
│   ├── mapped/            # Derived SI canonical feature Parquets (no raw CSVs committed)
│   └── synthetic/         # Legacy 9-PCAP diagnostic synthetic scan corpus
├── results/               # Aggregated V5 JSONs, predictions, 16 CSV/MD tables & 8 300-DPI figures
├── scripts/
│   ├── make_tables.py     # Regenerates all 16 CSV tables + PAPER_TABLES_V5.md from results/
│   ├── make_figures.py    # Regenerates all 8 300-DPI PNG/PDF figures from results/
│   └── build_paper.py     # Rebuilds self-contained PhantomTrace_Final_Paper_V6.docx from results/
├── Dockerfile             # Reproducible Python 3.14 container environment
├── .zenodo.json           # Zenodo archival descriptor
├── CITATION.cff
├── LICENSE
└── requirements.txt       # Pinned Python 3.14 dependencies (incl. torch==2.15.0+cpu)
```

---

## Installation

Python 3.12+ (verified on Python `3.14.4`, Ubuntu Linux) or Docker:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

Docker build and table regeneration:

```bash
docker build -t phantomtrace:v5 .
docker run --rm -v "$PWD/results:/workspace/results" phantomtrace:v5
```

To run the practitioner Streamlit/Scapy live inspection tool inside `tool/`:

```bash
cd tool
streamlit run app.py
```

---

## Datasets & Download Links

Raw public datasets are **not** redistributed (`data/raw/` and `data/external/` are gitignored). Official sources:

| Corpus | Provider / URL | Expected Local Path |
| :--- | :--- | :--- |
| **Cleaned CIC-IDS-2017** (Engelen et al.) | KU Leuven / Distrinet Improved CICIDS2017 (`10.1109/SPW53761.2021.00009`) | `data/raw/cicids2017_improved/` |
| **Raw CIC-IDS-2017** (`Friday PortScan`) | [UNB CIC-IDS-2017](https://www.unb.ca/cic/datasets/ids-2017.html) | `data/raw/cic-ids-2017/` |
| **CSE-CIC-IDS2018** (`01-03-2018`, `DoS`) | [Registry of Open Data on AWS](https://registry.opendata.aws/cse-cic-ids2018/) | `data/raw/cse-cic-ids2018/` |
| **UNSW-NB15** (`UNSW-NB15_1..4.csv`) | [UNSW Canberra](https://research.unsw.edu.au/projects/unsw-nb15-dataset) | `data/raw/unsw-nb15/` |
| **NF-ToN-IoT-v2** (`NetFlow v9`) | [UQ NFFDatasets](https://staff.itee.uq.edu.au/marius/NFFDatasets/) | `data/raw/nf-ton-iot-v2/` |
| **HIKARI-2021 & HIKARI-2022** (Keio Univ.) | [Zenodo Record 6463389](https://zenodo.org/records/6463389) (`10.3390/app11177868`) | `data/external/hikari/` |

Derived SI feature Parquets (`data/mapped/`) and materialized split partitions (`splits/`) are included so benchmark evaluation scripts and `scripts/make_tables.py` execute cleanly without redistributing raw CSVs.

---

## Reproducing All Benchmark Tables, Figures, & Manuscript

To regenerate all **16 CSV/Markdown tables** (`results/tables/table_*.csv`, `results/tables/PAPER_TABLES_V5.md`) and **8 300-DPI figures** (`results/figures/fig*.png`) strictly from serialized `results/` JSONs:

```bash
python scripts/make_tables.py
python scripts/make_figures.py
```

To rebuild the self-contained manuscript `PhantomTrace_Final_Paper_V6.docx` (including main Tables 1–12 and Appendices A–D) dynamically from `results/`:

```bash
python scripts/build_paper.py
```

To execute the entire benchmark suite from scratch (~2.5 hours on multi-core CPU):

```bash
python experiments/run_all.py
```

---

## Artifact Mapping

| Artifact / Output File | Producing Script | Manuscript Tables / Figures |
| :--- | :--- | :--- |
| `results/v4_splits_report.json` | `00_build_splits.py`, `07_v5_hikari_external.py` | Table 2, Table 3, Fig 1, Fig 5a |
| `results/metrics/primary_benchmark.json` | `01_primary_and_lodo.py`, `07_v5_hikari_external.py` | Table 4, Table 5, Fig 2 |
| `results/metrics/dos_cross_dataset.json` | `01_primary_and_lodo.py` | Table 7, Fig 8a |
| `results/metrics/operational_prevalence.json` | `02_operational_and_calib.py` | Table 10, Fig 7 |
| `results/ablation/unit_cleaning_dedup.json` | `03_ablations_unit_dedup.py` | Table 11 (top) |
| `results/ablation/v5_forensic_ablations.json` | `08_v5_forensic_ablations.py` | Table 3, Table 8, Table 8b, Table 9b, Table 9c, Table 12, Fig 4, Fig 6 |
| `results/calibration/v4_calibration_adaptation.json` | `04_adaptation_benchmark.py` | Table 9, Table 9b |
| `results/metrics/psri_loco_validation.json` | `05_psri_validation.py` | Table 8, Fig 3a, Fig 4 |
| `results/metrics/v4_statistics_and_shift.json` | `06_attribution_and_stats.py` | Table 5, Table 6, Table 11 (bottom), Fig 3b, Fig 5b |
| `results/shap/v4_importance.json` | `06_attribution_and_stats.py` | Fig 8b |
