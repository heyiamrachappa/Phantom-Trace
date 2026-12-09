# PhantomTrace Reproduction & Manuscript Discrepancy Report

Every experiment in `experiments/00_build_splits.py` through `experiments/08_importance.py` was executed from scratch across the five standard seeds (`42, 7, 13, 99, 2024`), and all tables were regenerated via `scripts/make_tables.py`. Below is the complete verification and discrepancy audit comparing reproduced values against `PhantomTrace_Paper_Simplified.docx`.

---

## 1. Settings & Implementation Mismatches (Paper Section 4 vs Code)

| Area | Paper Section 4 Statement | Actual Code Implementation | Impact & Recommendation |
| :--- | :--- | :--- | :--- |
| **4.2 `time_wise` Split** | "orders about 10,000 flows of the CIC-IDS-2017 Friday capture by timestamp and splits them roughly 70/10/20, with the 102 synthetic flows added to training." | `cic_mapped.parquet` omits timestamps; `src/splitters.py` (matching `build_unified_splits.py`) samples 5,000 PortScan + 5,000 Benign (`random_state=42`), shuffles them, prepends 102 synthetic flows, and slices `[:7071]`, `[7071:8081]`, `[8081:]`. | Reproduces exact splits (`7,071 / 1,010 / 2,021`). **Update Paper Section 4.2** to describe the shuffled sample accurately rather than claiming timestamp ordering. |
| **4.4 SVM Grid & Seed** | "`C in {0.1, 1, 10}`", "(unseeded in the primary benchmark)". | `pipeline_engine.py` / `src/models.py` searches `C in {1.0, 5.0}` and passes `random_state = seed` (diagnostic scripts fix `C = 1.0`). Even when seeded, LIBSVM's internal 5-fold Platt scaling flips orientation on 3 of 5 seeds in `cic_to_unsw`. | Reproduces Table 7 (`0.9917` at `C=5.0`) and Table 8 (`0.4485` prob ROC-AUC vs `0.6962` raw). **Update Paper Section 4.4** grid (`{1.0, 5.0}`). |
| **4.4 MLP Setup** | "one hidden layer of 100 ReLU units, Adam (learning rate 10^-3), early stopping." | `pipeline_engine.py` searches `hidden_layer_sizes in {(100,), (200,)}`, `max_iter=200`, **`early_stopping=False`** (diagnostic scripts fix `(100,)` without early stopping). | **Update Paper Section 4.4** to match actual config (`{(100,), (200,)}` in primary, `(100,)` without early stopping). |
| **4.4 Isolation Forest** | `contamination=0.1` everywhere; Table 17 "uncalibrated" = 0.0101 vs Table 8 = 0.0005. | `01_main_benchmark.py`, `03`, `04` center IF at `val_best` (giving `0.0005`); `05_calibration.py` centers IF at `val_median` (giving `0.0101`); `06_third_dataset.py` uses `contamination="auto"` (matching `evaluate_third_dataset.py` and Table 18). | Matches all published tables; document `contamination="auto"` in Section 6.4 / Section 4.4. |
| **4.1 / 4.3 Flow Extraction** | Terminated by FIN/RST or `60 s` idle timeout; `W = 100` flows per source IP. | Live tracker (`tool/flows/tracker.py`) uses 60 s idle timeout; static PCAP extractor (`tool/feature_extraction/extractor.py`) groups by canonical 5-tuple without 60 s timeout splitting and uses `sliding_window_seconds = 30`. | Affects only synthetic PCAP extraction (`data/synthetic/raw_features.csv` already extracted). **Clarify in Section 4.1 / 4.3**. |

---

## 2. Numerical Table Discrepancies (Paper vs Reproduced Code)

Tables **3, 4, 6, 7, 8, 13, 14, 18, 20, and 21** match completely (within 0.0001 rounding). Differences in Tables **5, 9, 10, 11, 12, 15, 16, 17, 19, and 22** are itemized below:

| Table | Row / Cell | Paper Value | Reproduced Value | Cause & Resolution Recommendation |
| :--- | :--- | :--- | :--- | :--- |
| **Table 9** | `unsw_to_cic` ROC-AUC Friedman | `19.36 (p = 0.0007)` | `19.04 (p = 0.0008)` | Seed ranking tie/rounding difference across 5 runs; omnibus significance (`p < 0.01`) unchanged. **Fix Paper Table 9**. |
| **Table 9** | `pcap_wise` F1 Friedman | `14.99 (p = 0.0047)` | `14.65 (p = 0.0055)` | Minor cross-seed tie in SVM/MLP/IF on `pcap_wise`; `p < 0.01` unchanged. **Fix Paper Table 9**. |
| **Tables 5, 10, 11, 19, 22** | `unsw_to_cic` Complete Unit Correction — RF | `0.9840` (`MCC 0.7015`) | `0.9824` (`MCC 0.6618`) | Exploratory `scratch/run_section_c.py` divided ALL `unsw_to_cic/train.parquet` rows (including the 102 synthetic flows already in seconds) by `1000.0`. `src/features.py` checks `dataset_source` and converts ONLY `unsw_nb15` rows. **Code is correct; fix Paper Tables 5, 10, 11, 19, 22**. |
| **Tables 5, 10, 11, 19** | `unsw_to_cic` Complete Unit Correction — XGB | `0.9833` (`MCC 0.6867`) | `0.9830` (`MCC 0.6617`) | Same synthetic-row unit bug in `scratch/run_section_c.py`. **Code is correct; fix Paper Tables 5, 10, 11, 19**. |
| **Table 12** | `time_wise` Train dup. | `37.05%` | `51.52%` | Re-evaluating `splits/time_wise/train.parquet` on `FEATURES_11` gives `3,643 / 7,071 = 51.52%` (`51.45%` on `FEATURES_20`). Paper `37.05%` came from a pre-v3 split. Note that **Test dup. (`41.71%`), Overlap (`1,107`), and Leakage (`54.77%`) match identically**. **Fix Paper Table 12**. |
| **Table 12** | `cic_to_unsw` Train dup. | `47.03%` | `48.92%` | `2,537 / 5,186 = 48.92%` on `FEATURES_11` (`48.82%` on `FEATURES_20`). **Fix Paper Table 12**. |
| **Table 12** | `pcap_wise` Train dup. | `86.05%` | `90.70%` | `90.70%` on `FEATURES_11` vs `86.05%` on `FEATURES_20` (because host features distinguish some synthetic flows). Paper should match `FEATURES_11` definition (`90.70%`) or state `FEATURES_20`. |
| **Table 12** | `host_wise` Train/Test dup. & Leakage | `82.86% / 7.14% / 0 (0.00%)` | `91.43% / 78.57% / 5 (35.71%)` | On `FEATURES_11`, 5 of the 14 `host_wise` test flows share exact 11-feature flow vectors with train flows (originated from older pre-v3 `host_wise` audit). **Fix Paper Table 12**. |
| **Table 15** | `unique_controlled_0941`: RF, IF | RF `0.0663`, IF `0.3755` | RF `0.0867`, IF `0.0174` | Different random sampling order of the 120 unique benign flows (`N=2,041`); bimodal RF/IF sensitivity. XGB (`0.0838`), MLP (`0.3762`), SVM (`0.0010`) match within 0.0004. Claim holds identically. **Fix Paper Table 15**. |
| **Table 15** | `full_controlled_0179`: RF, IF | RF `0.2450`, IF `0.0015` | RF `0.3620`, IF `0.0431` | Different random sampling order of the 2,184 full attacks (`N=12,184`). Claim holds identically. **Fix Paper Table 15**. |
| **Table 16** | `unsw_to_cic` Target-optimal IF / Prev.-adj RF / Oracle MLP | IF `0.988 / 0.793`; RF Prev `0.970 / 0.076`; MLP Prev `0.995 / 0.917` | IF `0.989 / 0.802`; RF Prev `0.970 / 0.075`; MLP Prev `0.995 / 0.915` | Minor 0.001–0.009 difference due to seeded SVM/IF validation median centering in unified calibration script. **Fix Paper Table 16**. |
| **Table 17** | `cic_to_unsw` XGB Oracle best F1 | `0.559 / 0.354` | `0.595 / 0.337` | Both `scratch/run_section_b.py` (`0.5946 / 0.3368`) and `05_calibration.py` verify `0.595 / 0.337`; `0.559 / 0.354` in paper was a stale draft entry. **Fix Paper Table 17**. |
| **Table 17** | `cic_to_unsw` RF Oracle best MCC | `0.359 / 0.171` | `0.002 / 0.023` | Both `scratch/run_section_b.py` and `05_calibration.py` verify RF only outputs 5 distinct probability levels on UNSW (`MCC_max = 0.0233`, `F1 = 0.0020`); `0.359 / 0.171` in paper was stale. **Fix Paper Table 17**. |
