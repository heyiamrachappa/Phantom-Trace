# PhantomTrace

**PhantomTrace: Unlabeled Shift-Risk Prediction, Cluster-Aware Auditing, and Inductive Domain Adaptation for Network Intrusion Detection**

PhantomTrace audits **9 model families** (**Random Forest**, **XGBoost**, **LightGBM**, **CatBoost**, **deterministic RBF SVM + validation L-BFGS Platt**, **Isolation Forest**, **MLP**, **Benign Autoencoder**, and **FT-Transformer**) across unit-corrected common-support (`5_core`) and full 11-feature SI (`11_si`) schemas, **10 random seeds** (`42, 7, 13, 99, 2024, 101, 202, 303, 404, 505`), **28 leakage-audited cohorts** spanning **5 public corpora** (**Cleaned & Raw CIC-IDS-2017**, **CSE-CIC-IDS2018**, **UNSW-NB15**, **NF-ToN-IoT-v2**, and Keio University **HIKARI-2021 / HIKARI-2022** encrypted TLS/Zeek captures), stratified IP-cluster bootstraps, split benign/attack IP Wilcoxon tests, 20-draw operational low-prevalence testing (`0.1%–10%`), label-free **PSRI** Leave-One-Target-Domain-Out (`LOTDO`) validation, and strictly target-label-isolated **inductive domain adaptation** (**CORAL**, **CORAL+Q**, **DANN**, **Sinkhorn OT**, **3-Way PSRI Gating**, and **MMD Gating**).

---

## Repository Structure

```text
Phantom-Trace/
├── tool/                  # Legacy real-time Streamlit/Scapy live capture & forensic UI
├── configs/
│   └── benchmark.yaml     # Locked V8 hyperparameters, 10 seeds & PSRI/MMD gate thresholds
├── src/                   # Unified V8 benchmark library
│   ├── features.py        # 5_core & 11_si schemas, SI timing/Timedelta mappers, Quantile & CORAL
│   ├── loaders.py         # CIC-IDS-2017, CSE-CIC-IDS2018, UNSW-NB15, NF-ToN-IoT-v2, HIKARI-21/22
│   ├── splitters.py       # 22 core temporal, IP-balanced, LODO & DoS Parquet split builders
│   ├── models.py          # Locked 9-model training & evaluation helpers
│   ├── metrics.py         # MCC, FPR, Alerts/10k, P@1000, ECE, Brier, stratified cluster CIs, W1/KS
│   ├── psri.py            # Label-free 4-axis PSRI_Orig (Eq. 1a) & Prior-Free PSRI_PF (Eq. 1b), MMD/C2ST/KS/BBSD & gate
│   ├── adaptation.py      # Strictly 50/50 inductive CORAL, CORAL+Q, DANN, Sinkhorn OT & gating
│   └── stats.py           # Holm-McNemar, worst-IP tails & split benign/attack IP Wilcoxon tests
├── experiments/           # Runnable V8 experimental suite
│   ├── 00_build_splits.py
│   ├── 01_primary_and_lodo.py
│   ├── 02_operational_and_calib.py
│   ├── 03_ablations_unit_dedup.py
│   ├── 07_v5_hikari_external.py       # 6 Keio HIKARI-2021 / HIKARI-2022 external & 1-yr drift cohorts
│   ├── 04_adaptation_benchmark.py     # 10-cohort 8-adaptor benchmark + 3-way PSRI vs MMD portfolio
│   ├── 05_psri_validation.py          # N=351 obs, N_dir=28 dedup LOTDO, AUSUC & unseen HIKARI test
│   ├── 06_attribution_and_stats.py    # 13-cohort stratified CIs, split Wilcoxon, E8 importance & shift
│   ├── 08_v5_forensic_ablations.py    # CORAL vs +Q decomp, ToN uint32 unwrap, PSRI_PF & 6-fold LOTDO audit
│   └── run_all.py                     # End-to-end V8 orchestrator
├── splits/                # Exact Parquet train/val/test splits + metadata IDs (28 cohorts)
├── data/
│   ├── mapped/            # Derived SI canonical feature Parquets (no raw CSVs committed)
│   └── synthetic/         # Legacy 9-PCAP diagnostic synthetic scan corpus
├── results/               # Aggregated V8 JSONs, 16 CSV tables & 8 300-DPI figures (results/predictions/ is gitignored)
├── scripts/
│   ├── make_tables.py     # Regenerates all 16 CSV tables from results/
│   ├── make_figures.py    # Regenerates all 8 300-DPI PNG/PDF figures from results/
│   └── build_paper.py     # Rebuilds the self-contained V8 manuscript & Appendix A (Tables A1–A21) from results/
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

To regenerate all **16 CSV tables** (`results/tables/table_*.csv`) and **8 300-DPI figures** (`results/figures/fig*.png`) strictly from serialized `results/` JSONs:

```bash
python scripts/make_tables.py
python scripts/make_figures.py
```

To rebuild the self-contained **V8** manuscript (Tables 1–8 and Appendix Tables A1–A21) dynamically from `results/`:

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
| `results/ablation/v5_forensic_ablations.json` | `08_v5_forensic_ablations.py` | **Prior-Free `PSRI_PF`** (`0.9688` dir AUROC / `0.7127` unseen HIKARI), Tables 3, 6, 7, A10, A11, A14, A20; Figs 5b, 6 |
| `results/calibration/v4_calibration_adaptation.json` | `04_adaptation_benchmark.py` | Table 7, A12, A13, A14, A15; Fig 6 |
| `results/metrics/psri_loco_validation.json` | `05_psri_validation.py` | Original `PSRI_Orig` & baselines (`MMD 0.7127`, `PSRI_Orig 0.3936`), Tables 6, A10, A11; Figs 3a, 5 |
| `results/metrics/v4_statistics_and_shift.json` | `06_attribution_and_stats.py` | Table 5, A7, A9, A18, A21; Figs 3b, 4b, 8b |
| `results/shap/v4_importance.json` | `06_attribution_and_stats.py` | Fig 8b |

> **Note on `results/predictions/`:** Raw per-seed prediction Parquet files (~2.3 GB) are generated locally by `experiments/run_all.py` and intentionally excluded from Git tracking via `.gitignore` to stay within GitHub's push size limits. All aggregated JSON metrics, CSV tables, and figures are committed.

---

## Methodological Clarifications

### Prior-Free `PSRI_PF` vs. Original `PSRI_Orig`
- **Original `PSRI_Orig` (Eq. 1a):** `1 - (1 - r_axis_a) * (1 - r_w1) * (1 - r_ood)`, exposed as `r_data_nor` in `src/psri.py` and evaluated in `results/metrics/psri_loco_validation.json` (`0.3936` AUROC on unseen HIKARI due to prior-sensitive `r_supp`).
- **Prior-Free `PSRI_PF` (Eq. 1b):** `1 - (1 - r_schema) * (1 - r_w1) * (1 - r_ood)`, exposed as `r_data_nor_pf` in `src/psri.py` and evaluated in `experiments/08_v5_forensic_ablations.py` → `results/ablation/v5_forensic_ablations.json` (`a3_lotdo_and_psri_diagnostics.lotdo_and_subset_auroc`), achieving **`0.9688`** AUROC across 28 deduplicated directions and **`0.7127`** AUROC on unseen HIKARI (tying `baseline_mmd` at `0.7127`).

### Adaptation 50/50 Split Stratification & Sensitivity Check
In `experiments/04_adaptation_benchmark.py`, the benchmark harness creates the single `seed=42` 50/50 `target_adapt` / `target_eval` split using `train_test_split(..., stratify=y)` so both evaluation halves share identical class prevalence; **no adaptation algorithm consumes target labels**. A single-seed (`seed=42`) sensitivity check replacing `stratify=y` with `stratify=None` across `unsw_to_cic`, `cic_to_unsw`, `cic17_to_cic18`, and `hikari_21_to_22_longitudinal` (`random_forest`, `xgboost`) shows:
- **Unadapted (`none`):** nearly invariant (`max |ΔMCC| = 0.0064`, `max |ΔFPR| = 0.0006`).
- **Alignment-only (`coral`):** stable on 7/8 pairs (`|ΔMCC| ≤ 0.0292`), with one threshold-boundary flip on `cic17_to_cic18` RF (`-0.0062 → +0.1627`).
- **Quantile-matched (`coral+Q`):** sensitive to single-split variance on two cases (`unsw_to_cic` RF: `+0.8027 → +0.6170`; `hikari_21_to_22_longitudinal` XGB: `+0.1329 → -0.0857`), consistent with the single-split limitation noted in Section 8.3 of the manuscript.
