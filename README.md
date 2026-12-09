# PhantomTrace

**PhantomTrace: A Reproducible Cross-Dataset and Temporal Evaluation Framework for Machine Learning-Based Network Reconnaissance Detection**

PhantomTrace audits five machine-learning model families (**Random Forest**, **XGBoost**, **SVM**, **Isolation Forest**, **MLP**) across five evaluation strategies (`unsw_to_cic`, `cic_to_unsw`, `time_wise`, `pcap_wise`, `host_wise`), two feature schemas (`11_features`, `20_features`), and five random seeds (`42, 7, 13, 99, 2024`) on **CIC-IDS-2017**, **UNSW-NB15**, **NF-ToN-IoT-v2**, and a 102-flow synthetic scan corpus.

---

## Repository Structure

```text
Phantom-Trace/
├── tool/                  # Original Streamlit/Scapy real-time capture & forensic dashboard
├── src/                   # Core benchmark library
│   ├── features.py        # 11- & 20-feature schemas, corpus mappers, SI unit conversion
│   ├── loaders.py         # Raw/mapped corpus & split Parquet loaders
│   ├── splitters.py       # Split builders, row-ID tracking, duplicate/leakage auditing
│   ├── models.py          # Model configs, validation tuning, IF orientation/thresholding
│   └── metrics.py         # F1, MCC, BA, PPR, all-positive baseline, exact threshold search
├── experiments/           # One runnable script per experimental section
│   ├── 00_build_splits.py
│   ├── 01_main_benchmark.py
│   ├── 02_statistics.py
│   ├── 03_unit_ablation.py
│   ├── 04_duplicate_audit.py
│   ├── 05_calibration.py
│   ├── 06_third_dataset.py
│   ├── 07_common_support.py
│   ├── 08_importance.py
│   └── run_all.py
├── splits/                # Materialized train/val/test Parquet splits + source row-ID CSVs
├── data/
│   ├── synthetic/         # 9 synthetic PCAPs (102 flows: 84 recon, 18 benign) + raw_features.csv
│   ├── mapped/            # Derived 20-feature mapped Parquets (no raw public CSVs)
│   └── raw/               # Gitignored folder for manually downloaded public datasets
├── results/               # Aggregated metrics JSON/CSV, per-run predictions, tables, figures
├── scripts/
│   └── make_tables.py     # Regenerates paper Tables 3–22 and Figures 2–5 from results/
├── DISCREPANCY_REPORT.md  # Cell-by-cell audit comparing reproduced outputs to manuscript
├── CITATION.cff
├── LICENSE
└── requirements.txt       # Pinned Python package versions
```

---

## Installation

Python 3.10+ (tested on Python 3.14.4, Ubuntu Linux) is required:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

To run the legacy interactive Streamlit/Scapy dashboard inside `tool/`:

```bash
cd tool
streamlit run app.py
```

---

## Datasets & Download Links

Raw public datasets are **not** redistributed in this repository. To rebuild mapped feature tables from raw files, download them from their original providers and place them in `data/raw/`:

| Corpus | Provider / URL | Expected Local Path |
| :--- | :--- | :--- |
| **CIC-IDS-2017** (Friday Afternoon PortScan) | [UNB CIC-IDS-2017](https://www.unb.ca/cic/datasets/ids-2017.html) | `data/raw/cic-ids-2017/Friday-WorkingHours-Afternoon-PortScan.pcap_ISCX.csv` |
| **UNSW-NB15** (`UNSW-NB15_1.csv`) | [UNSW-NB15 Dataset](https://research.unsw.edu.au/projects/unsw-nb15-dataset) | `data/raw/unsw-nb15/UNSW-NB15_1.csv` |
| **NF-ToN-IoT-v2** (`scanning` & `Benign`, first 200k rows) | [UQ NFFDatasets](https://staff.itee.uq.edu.au/marius/NFFDatasets/) / HuggingFace `Nora9029/NF-ToN-IoT-v2` | `data/raw/nf-ton-iot-v2/NF-ToN-IoT-v2.csv` (or fetched via `datasets` if `data/mapped/ton_iot_mapped.parquet` is absent) |
| **Synthetic Scan Corpus** (9 PCAPs, 102 flows: 84 recon, 18 benign) | Included in repository | `data/synthetic/pcaps/*.pcap`, `data/synthetic/raw_features.csv` |

Derived canonical 20-feature Parquets (`data/mapped/`) and exact split partitions (`splits/`) are included so every benchmark script and `scripts/make_tables.py` runs immediately after cloning.

---

## Reproducing the Paper

To regenerate all tables (`results/tables/table_*.csv`, `results/tables/PAPER_TABLES.md`) and figures (`results/figures/fig*.png`) directly from included `results/`:

```bash
python scripts/make_tables.py
```

To re-run every experiment from scratch across all five seeds (`42, 7, 13, 99, 2024`):

```bash
python experiments/run_all.py
python scripts/make_tables.py
```

Or run individual sections:

```bash
python experiments/00_build_splits.py      # Splits & mapping audit (~1.5 s)
python experiments/01_main_benchmark.py    # 250-run benchmark + per-run predictions (~6 min)
python experiments/02_statistics.py        # Friedman & Wilcoxon tests (< 1 s)
python experiments/03_unit_ablation.py     # Unit ablation & complete SI benchmark (~6.5 min)
python experiments/04_duplicate_audit.py   # Duplicate audit, caps, controlled prevalence (~5 min)
python experiments/05_calibration.py       # Calibration & exact unique-score thresholds (~6 min)
python experiments/06_third_dataset.py     # NF-ToN-IoT-v2 evaluation (~2.5 min)
python experiments/07_common_support.py    # Common-support 5- & 7-feature ablation (~3.5 min)
python experiments/08_importance.py        # Permutation & tree-gain importance (~15 s)
```

### Expected Runtime & Hardware
Measured end-to-end on an **Intel Core i7-12700H** (16 vCPUs, 16 GB RAM, Ubuntu Linux, Python 3.14.4): **~30 minutes** for the full suite (`00`–`08`), or **~2 seconds** for `scripts/make_tables.py` alone.

---

## Paper Table & Figure Mapping

| Paper Artifact | Generating Script | Output Artifact (`results/`) |
| :--- | :--- | :--- |
| **Tables 3–4** (Splits & canonical feature mapping) | `experiments/00_build_splits.py` | `unified_splits_report.json`, `feature_mapping_report.json` |
| **Tables 5–8, 20** (Headline, temporal, cross-corpus, 11 vs 20 schema) | `experiments/01_main_benchmark.py` | `metrics/main_summary.json`, `predictions/<strat>/<schema>/<model>_seed<seed>.parquet` |
| **Table 9** (Friedman & Wilcoxon tests) | `experiments/02_statistics.py` | `metrics/statistical_tests.json` |
| **Tables 10–11** (Unit ablation & SI benchmark) | `experiments/03_unit_ablation.py` | `ablation/unit_mismatch_ablation.json`, `ablation/complete_unit_benchmark.json` |
| **Tables 12–15** (Duplicate audit, caps, controlled prevalence) | `experiments/04_duplicate_audit.py` | `metrics/duplicate_audit.json`, `metrics/duplicate_sensitivity.json`, `metrics/controlled_prevalence.json` |
| **Tables 16–17** (Calibration & exact threshold search) | `experiments/05_calibration.py` | `calibration/threshold_calibration.json`, `calibration/threshold_calibration.csv` |
| **Table 18** (Third-dataset NF-ToN-IoT-v2) | `experiments/06_third_dataset.py` | `metrics/third_dataset_ton_iot.json`, `metrics/third_dataset_ton_iot.csv` |
| **Table 19** (Common-support ablation) | `experiments/07_common_support.py` | `ablation/common_support.json` |
| **Table 21** (Permutation & tree-gain importance) | `experiments/08_importance.py` | `shap/feature_importance_summary.json` |
| **Tables 3–22, Figs. 2–5** | `scripts/make_tables.py` | `tables/table_*.csv`, `tables/PAPER_TABLES.md`, `figures/fig*.png` |

---

## Known Limitations & Code-Paper Notes

1. **SVM Platt Scaling Nondeterminism (`cic_to_unsw`):** LIBSVM's internal 5-fold cross-validated Platt calibration flips probability ranking across seeds on `cic_to_unsw` (`ROC-AUC = 0.4485 ± 0.0642` on `predict_proba` vs `0.6962` on raw `decision_function`). Table 8 reports raw decision-score ROC-AUC.
2. **Primary Benchmark Search Grids vs Section 4.4 Prose:** `experiments/01_main_benchmark.py` reproduces the paper's exact primary benchmark using `SVM C ∈ {1.0, 5.0}` and `MLP hidden_layer_sizes ∈ {(100,), (200,)}` (`max_iter=200`, `early_stopping=False`), whereas Section 4.4 prose originally listed `{0.1, 1, 10}` and early stopping.
3. **`time_wise` Partition Construction:** Constructed from `cic_mapped.parquet` (which omits raw timestamps) by randomly sampling 5,000 PortScan + 5,000 benign flows (`random_state=42`), shuffling, prepending the 102 synthetic flows, and slicing 70/10/20.
4. **Full Audit Details:** See [`DISCREPANCY_REPORT.md`](DISCREPANCY_REPORT.md) for a complete cell-by-cell comparison between reproduced results and the original manuscript.

---

## License

Released under the [MIT License](LICENSE). See [CITATION.cff](CITATION.cff) for citation metadata.
