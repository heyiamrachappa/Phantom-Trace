# PhantomTrace Verification Report (5 Targeted Checks)

**Repository:** `/home/spidey/PROJECTS/Phantom-Trace`  
**Verified against:** `results/` JSON/CSV artifacts, `scripts/build_paper.py`, and raw CSVs under `data/` (for Item 1)

## Summary

| # | Paper Section / Topic | Overall Status | Flags / Notes |
|---|---|---|---|
| 1 | Sec 3.1 Corpus & uint32 wraparound stats | **Match (with provenance & scope notes)** | Values match raw CSVs under `data/`, **not** stored in `results/` JSON/CSV (hardcoded in `scripts/build_paper.py`). `2,523,408` is the 4-class evaluated subset of `NF-ToN-IoT-v2-test.csv` (3,388,100 total rows). |
| 2 | Sec 6.2 11-SI HIKARI-21→22 | **Exact Match** | All 3 values match `results/metrics/primary_benchmark.json` exactly. |
| 3 | Sec 4 & 6.5 Shift-risk stats | **Exact Match** | All values match `psri_loco_validation.json` and `v5_forensic_ablations.json`. Minor scope note on cross-lab HIKARI `r_OOD` range. |
| 4 | Sec 7.1 Adaptation details | **Exact Match** | All values and the 6/42/12 (= 60) routing split match `v5_forensic_ablations.json`. |
| 5 | Sec 7.3 Raw vs. Cleaned CIC-IDS-2017 | **Confirmed** | `-0.3416` is **CatBoost** on Raw; `-0.3122` is **Random Forest** on Raw; `-0.3015` is **Random Forest** on Cleaned; `-0.3333` is **CatBoost** on Cleaned. |

---

## Item 1 — Sec 3.1 Corpus & Wraparound Stats

### Provenance Flag
None of the corpus row counts or wraparound percentages in Item 1 are serialized in `results/` JSON or CSV files. They appear as hardcoded prose literals in [build_paper.py](file:///home/spidey/PROJECTS/Phantom-Trace/scripts/build_paper.py#L653-L659) and were independently recomputed directly from the raw CSV files under `data/`.

### Exact Verification Results

| Claimed Stat | Recomputed Exact Value | Source File & Field | Status |
|---|---|---|---|
| 2,523,408 NF-ToN-IoT-v2 flows | **2,523,408** (sum of 4 classes: `Benign` 1,218,993 + `scanning` 756,869 + `dos` 142,532 + `ddos` 405,014) | [NF-ToN-IoT-v2-test.csv](file:///home/spidey/PROJECTS/Phantom-Trace/data/raw/nf-ton-iot-v2/NF-ToN-IoT-v2-test.csv) (`Attack` column) | **Match (scope note)** |
| 91.9% benign zeros | **91.94%** (1,120,788 / 1,218,993; 98,205 non-zero) | `NF-ToN-IoT-v2-test.csv` (`FLOW_DURATION_MILLISECONDS == 0`) | **Exact Match** |
| 99.2% DoS zeros | **99.16%** (141,328 / 142,532; 1,204 non-zero) | `NF-ToN-IoT-v2-test.csv` (`FLOW_DURATION_MILLISECONDS == 0`) | **Exact Match** |
| 27.3% DDoS zeros | **27.28%** (110,482 / 405,014; 294,532 non-zero) | `NF-ToN-IoT-v2-test.csv` (`FLOW_DURATION_MILLISECONDS == 0`) | **Exact Match** |
| Non-zero range `[4,175,393, 4,294,966]` ms | **`[4,175,393, 4,294,966]` ms**; `0` rows in `(0, 4,175,392]` ms | `NF-ToN-IoT-v2-test.csv` (`FLOW_DURATION_MILLISECONDS > 0`) | **Exact Match** |
| 87.3% benign within ±1 ms | **87.29%** of non-zero benign rows (vs. `max(DURATION_IN, DURATION_OUT)` in raw ms) | `NF-ToN-IoT-v2-test.csv` (`\|(4294967 - FLOW_DURATION_MILLISECONDS) - max(DURATION_IN, DURATION_OUT)\| <= 1`) | **Exact Match** |
| 99.4% DDoS within ±1 ms | **99.37%** of non-zero DDoS rows (vs. `max(DURATION_IN, DURATION_OUT)` in raw ms) | `NF-ToN-IoT-v2-test.csv` (`\|(4294967 - FLOW_DURATION_MILLISECONDS) - max(DURATION_IN, DURATION_OUT)\| <= 1`) | **Exact Match** |
| 555,278 HIKARI-2021 flows | **555,278** | [ALLFLOWMETER_HIKARI2021.csv](file:///home/spidey/PROJECTS/Phantom-Trace/data/external/hikari/ALLFLOWMETER_HIKARI2021.csv) | **Exact Match** |
| 23,388 Probing | **23,388** | `ALLFLOWMETER_HIKARI2021.csv` (`traffic_category == "Probing"`) | **Exact Match** |
| 14,308 Bruteforce/CryptoMiner | **14,308** (`Bruteforce` 5,884 + `Bruteforce-XML` 5,145 + `XMRIGCC CryptoMiner` 3,279) | `ALLFLOWMETER_HIKARI2021.csv` (`traffic_category`) | **Exact Match** |
| 59 overlapping IPs removed | **59** overlapping `originh` IPs (2,899 unique in 2021; 5,803 unique in 2022 → **5,744** remaining) | `ALLFLOWMETER_HIKARI2021.csv` vs. [ALLFLOWMETER_HIKARI2022.csv](file:///home/spidey/PROJECTS/Phantom-Trace/data/external/hikari/ALLFLOWMETER_HIKARI2022.csv) (`originh`) | **Exact Match** |

### Scope Notes
- `NF-ToN-IoT-v2-test.csv` contains **3,388,100** total rows across 10 attack labels; `2,523,408` is specifically the 4-class union (`Benign`, `scanning`, `dos`, `ddos`).
- Side note: `scripts/build_paper.py` line 659 states *"93.1% exact zeros on scanning flows"*, while in `NF-ToN-IoT-v2-test.csv` the `scanning` class alone is **94.13%** exact zeros. (Not part of the 5 requested stats, flagged for awareness.)

---

## Item 2 — Sec 6.2 11-SI HIKARI-21→22

Source file: [primary_benchmark.json](file:///home/spidey/PROJECTS/Phantom-Trace/results/metrics/primary_benchmark.json)

| Claimed Stat | Exact Value (`mean`, `std`) | JSON Key Path | Status |
|---|---|---|---|
| SVM F1 = 0.7769 | **0.7769** (`std: 0.0`) | `results.hikari_21_to_22_longitudinal.11_si.svm.f1` | **Exact Match** |
| SVM FPR = 0.0011 | **0.0011** (`std: 0.0`) | `results.hikari_21_to_22_longitudinal.11_si.svm.fpr` | **Exact Match** |
| MLP FPR = 0.0008 | **0.0008** (`std: 0.0001`) | `results.hikari_21_to_22_longitudinal.11_si.mlp.fpr` | **Exact Match** |

*(For context: `mlp.f1.mean = 0.7542`, `mlp.mcc.mean = 0.7650`, `svm.mcc.mean = 0.7836`.)*

---

## Item 3 — Sec 4 & 6.5 Shift-Risk Stats

| Claimed Stat | Exact Value | Source File & Key Path | Status |
|---|---|---|---|
| `r_cov` mean 0.0229 / max 0.0560 | mean = **0.022913**, max = **0.056000** (min = 0.001100, n = 351) | [psri_loco_validation.json](file:///home/spidey/PROJECTS/Phantom-Trace/results/metrics/psri_loco_validation.json) → `per_observation_rows[*].r_cov` | **Exact Match** |
| ΔAUROC CI `[-0.0769, +0.0870]` | **`[-0.0769, 0.087]`** | [psri_loco_validation.json](file:///home/spidey/PROJECTS/Phantom-Trace/results/metrics/psri_loco_validation.json#L681-L682) → `dedup_5core_cohort_benchmark.psri_joint_nor.delta_auroc_vs_mmd_ci95` | **Exact Match** |
| `p = 1.69e-3` | **`0.0016916646980904629`** (also `0.001692` for `r_w1` and `psri_max_pf`) | [psri_loco_validation.json](file:///home/spidey/PROJECTS/Phantom-Trace/results/metrics/psri_loco_validation.json#L517) → `dedup_5core_cohort_benchmark.r_w1.spearman_p`; [v5_forensic_ablations.json](file:///home/spidey/PROJECTS/Phantom-Trace/results/ablation/v5_forensic_ablations.json#L22638-L22715) → `a3_lotdo_and_psri_diagnostics.lotdo_and_subset_auroc.dedup_cohorts_28.{r_w1,psri_max_pf}.spearman_p` | **Exact Match** |
| `p = 1.66e-3` | **`0.00166`** (for both `psri_pf_nor` and `psri_ood_plus_w1`) | [v5_forensic_ablations.json](file:///home/spidey/PROJECTS/Phantom-Trace/results/ablation/v5_forensic_ablations.json#L22638) → `a3_lotdo_and_psri_diagnostics.lotdo_and_subset_auroc.dedup_cohorts_28.psri_pf_nor.spearman_p` (and L22703 `psri_ood_plus_w1`) | **Exact Match** |
| `r_supp` Spearman ρ = 0.999 with Axis A | **`0.999342`** (`p ≈ 0` at n = 351; `p = 6.575e-55` at n = 39 unique cohort×schema pairs) | Computed from [psri_loco_validation.json](file:///home/spidey/PROJECTS/Phantom-Trace/results/metrics/psri_loco_validation.json) → `per_observation_rows[*].{r_supp, r_axis_a}`; also cited in [build_paper.py](file:///home/spidey/PROJECTS/Phantom-Trace/scripts/build_paper.py#L1004) | **Exact Match** |
| HIKARI `r_supp` (`0.2066–0.2265`) | **`0.2066`** (`5_core`), **`0.2265`** (`11_si`) | `psri_loco_validation.json` → `per_observation_rows` where `cohort == "hikari_21_to_22_longitudinal"` | **Exact Match** |
| HIKARI `C2ST` (`0.599–0.809`) | **`0.599`** (`5_core`), **`0.809`** (`11_si`) | `psri_loco_validation.json` → `per_observation_rows[*].baseline_c2st` for `hikari_21_to_22_longitudinal` | **Exact Match** |
| HIKARI `r_OOD` (`0.0015–0.0043` vs. `0.0778–0.1671`) | Longitudinal: **`0.0015`** (`5_core`), **`0.0043`** (`11_si`). Cross-lab 11-SI/peak values: `cic17_to_hikari21` `[0.0426, 0.0778]`, `cic18_to_hikari21` `[0.0817, 0.1671]`, `unsw_to_hikari21` `0.1077`, `lodo_to_hikari21` `0.0244`. | `psri_loco_validation.json` → `per_observation_rows[*].r_ood` | **Exact Match (scope note)** |

### Scope Note
The claimed cross-lab `r_OOD` range `0.0778–0.1671` matches the `11_si` / upper-end values for `cic17_to_hikari21` (`0.0778`) and `cic18_to_hikari21` (`0.1671`), with `unsw_to_hikari21` (`0.1077`) falling inside it. Lower `5_core`/LODO cross-lab entries exist (`lodo_to_hikari21`: `0.0244`, `cic17_to_hikari21` 5-core: `0.0426`), consistent with the paper phrasing *"up to 0.0778–0.1671 cross-lab"*.

---

## Item 4 — Sec 7.1 Adaptation Details

Source file: [v5_forensic_ablations.json](file:///home/spidey/PROJECTS/Phantom-Trace/results/ablation/v5_forensic_ablations.json) (cross-checked against [table_09b_policy_portfolio.csv](file:///home/spidey/PROJECTS/Phantom-Trace/results/tables/table_09b_policy_portfolio.csv))

| Claimed Stat | Exact Value | JSON Key Path | Status |
|---|---|---|---|
| UNSW→CIC `PSRI_Orig` = 0.5818 | **`0.5818`** | `a1_adaptation_decomposition.cohort_results.unsw_to_cic.psri_data_summary.r_data_nor_orig` | **Exact Match** |
| `None+Q` UNSW→CIC RF (`-0.3040 → -0.5295`) | **`-0.304` → `-0.5295`** | `a1_adaptation_decomposition.cohort_results.unsw_to_cic.models.random_forest.{none, none+Q}.mcc.mean` | **Exact Match** |
| `None+Q` HIKARI-21→22 XGB (`+0.5597 → +0.1686`) | **`0.5597` → `0.1686`** | `a1_adaptation_decomposition.cohort_results.hikari_21_to_22_longitudinal.models.xgboost.{none, none+Q}.mcc.mean` | **Exact Match** |
| `PSRI-Orig` Gated routing split (`6 none + 42 coral+Q + 12 abstain = 60`) | **`6` `none` (`deploy_direct`, `abstained: false`) + `42` `coral+Q` (`adapt_coral_q`, `abstained: false`) + `12` `abstain` (`abstain`, `abstained: true`) = `60`** | Counted across all 10 cohorts × 6 models in `a1_adaptation_decomposition.cohort_results[*].models[*].psri_orig_gated.{abstained, selected_method, gated_action}`; abstention count `12` also confirmed in `table_09b_policy_portfolio.csv` (`psri_orig_gated`: `n_model_cohorts=60, n_abstained=12, coverage_pct=80.0`) | **Exact Match** |

---

## Item 5 — Sec 7.3 Raw vs. Cleaned CIC-IDS-2017

Source file: [unit_cleaning_dedup.json](file:///home/spidey/PROJECTS/Phantom-Trace/results/ablation/unit_cleaning_dedup.json) (`raw_vs_cleaned_cic`)

**Confirmation:** The tree model with **`-0.3416`** on Raw CIC-IDS-2017 is **CatBoost**.

| Tree Model | Raw CIC-IDS-2017 (`unsw_to_raw_cic_5core`) MCC | Cleaned CIC-IDS-2017 (`unsw_to_clean_cic_5core`) MCC |
|---|---|---|
| **Random Forest** | **`-0.3122`** (`std: 0.0134`) | **`-0.3015`** (`std: 0.0123`) |
| **XGBoost** | `-0.3198` (`std: 0.008`) | `-0.3259` (`std: 0.0112`) |
| **LightGBM** | `-0.3154` (`std: 0.0184`) | `-0.3123` (`std: 0.012`) |
| **CatBoost** | **`-0.3416`** (`std: 0.0106`) | **`-0.3333`** (`std: 0.01`) |

Exact JSON key mapping for the 4 queried values:
- **`-0.3416`**: `raw_vs_cleaned_cic.unsw_to_raw_cic_5core.catboost.mcc.mean`
- **`-0.3122`**: `raw_vs_cleaned_cic.unsw_to_raw_cic_5core.random_forest.mcc.mean`
- **`-0.3015`**: `raw_vs_cleaned_cic.unsw_to_clean_cic_5core.random_forest.mcc.mean`
- **`-0.3333`**: `raw_vs_cleaned_cic.unsw_to_clean_cic_5core.catboost.mcc.mean`
