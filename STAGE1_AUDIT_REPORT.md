# Stage 1 Forensic Audit & Hostile Reviewer Report

**Branch:** `stage1-audit-and-errors` (branched from `journal-strengthening-v9`; NOT merged/pushed to `main`)  
**Evidence Files:**
- [experiments/stage1_reproduce_and_audit.py](file:///home/spidey/PROJECTS/Phantom-Trace/experiments/stage1_reproduce_and_audit.py)
- [results/audit/stage1_audit_results.json](file:///home/spidey/PROJECTS/Phantom-Trace/results/audit/stage1_audit_results.json)
- [tests/test_stage1_invariants.py](file:///home/spidey/PROJECTS/Phantom-Trace/tests/test_stage1_invariants.py)

---

## 1. Investigation of Every `ROC AUC < 0.20` (`148` total entries)

Across all benchmark JSONs we found **`148` entries with `ROC AUC < 0.20`**:
- `primary_benchmark.json`: `30`
- `dos_cross_dataset.json`: `5`
- `unit_cleaning_dedup.json`: `6` (`raw_vs_cleaned_cic` + `unit_ablation`)
- `v9_external_iot23_validation.json`: `46` (19 cohort-schemas affected)
- `v9_byte_definition_ablation.json`: `61` (payload + IP modes)

**Verdict:** None are caused by inverted binary `{0, 1}` label polarity in `src/features.py` (verified in `TestLabelMatching`). Instead, **six concrete data/feature/task defects** explain every cluster:

| # | Root Cause | Exact Affected Transfers / Evidence | Verified Numbers |
|---|---|---|---|
| **E1** | **UNSW-NB15 `flow_interval_mean` is ~2× too large (CODE BUG)** | `src/features.py:map_unsw_df` computes `(sinpkt + dinpkt) / 2.0`, averaging two *per-direction* IATs rather than bidirectional `dur / (spkts + dpkts - 1)`. Affects `unsw_to_cic`, `cic_to_unsw`, `unsw_to_ton`, `unsw_to_cic18`, `unsw_to_hikari21`, `dos_unsw_to_*`, `unsw_to_iot23_*`. | UNSW median `iat/(dur/pkts) = 2.142` (`IQR 2.045–2.224`, **`93.85% > 1.8`**) vs. CIC17 `1.111`, CIC18 `1.071`, HIKARI21 `1.040`. Flagged as `expectedFailure` in `test_unsw_iat_invariant_known_2x_bug`. |
| **E2** | **Zeek exporter bug/omission on IoT-23 Capture 1-1** | Explains `verify_payload_bytes` `ρ = 0.2744` (`exact = 34.09%`) AND `ip_bytes`/`pkts` mismatch on TCP. | **UDP (`402,377` flows, 66.1%):** `399,640` 1-pkt benign `12 B`-payload UDP flows have `z_payload_bytes = 0` in Zeek (`99.51%` zero) while PCAP extracts `12 B` (`dp = -12.0`) and matches `z_ip_bytes` **`99.88%`**. **TCP (`206,147` flows, 33.9%):** `payload` matches Zeek **`99.68%`**, while `187,965` flows (**91.2%**) have `di = -120.0` (2 extra 60 B TCP SYN retransmits in PCAP omitted by Zeek; `z_ip_bytes` & `z_pkts` match only **`8.38%`**). |
| **E3** | **True class-conditional feature inversions (`P(X\|Y=1)` vs `P(X\|Y=0)` flips)** | `cic17_to_hikari21`, `hikari21_to_cic17`, `unsw_to_hikari21`, `lodo_to_hikari21`, `ton_to_iot23_cap1` (`0.028` AUC, `-0.93` MCC), `cic17_to_iot23_cap1` (`0.019` AUC). | CIC17 PortScan attack = 2 pkts / `0 B` (`SrcAUC 0.017`) vs. HIKARI-21 Probing = 23 pkts / `9,119 B` (`TgtAUC 0.857`). ToN scanning = 1 pkt / `40 B` (`SrcAUC 0.133`) vs. IoT-23 Cap 1-1 = 5 pkts / `300 B` TCP SYN scans over 1-pkt `40 B` benign UDP (`TgtAUC 0.982`). |
| **E4** | **CIC-IDS-2018 DoS zero-byte artifact** | `dos_cic17_to_cic18` SVM (`ROC = 0.0085`), MLP (`0.0098`); `dos_unsw_to_cic18` SVM (`0.0341`), XGB (`0.0640`). | Same attack name produces opposite flows: **CIC17 `DoS Hulk`** median = `14 pkts / 11,948 B / 0.163 s` vs. **CIC18 `DoS attacks-Hulk`** median = `2 pkts / 0 B (94.47% zero!) / 0.0132 s`; **CIC17 `Slowhttptest`** = `7 pkts / 536 B / 108.8 s` vs. **CIC18 `SlowHTTPTest`** = `2 pkts / 0 B (100.00% zero!) / 0.0000 s`. |
| **E5** | **Cross-attack-class & capture-source confounds in IoT-23 Task 1/4** | `experiments/13_external_iot23_and_paired_bootstrap.py` & `14_byte_definition_ablation.py` evaluated **Reconnaissance** source splits on **`iot23_cap34_dos` (DDoS)** (`72/216` obs = 1/3 of Task 1!). Also `iot23_dos_cap34_ip_si.parquet` mixes **different captures/devices** (`1,446` Cap-20 + `440` Honeypot-4 + `1,115` Cap-34). | Single-host dominance: `cap1` `99.93%` from `192.168.100.103` (`96.4%` exact 5-core dups); `cap3` `99.997%` from `192.168.2.5`; `cap34_dos` `100%` of attack flows from 1 host (`192.168.1.195`). |
| **E6** | **Attack-taxonomy drift inside existing cohorts** | `cic17_to_cic18`/`unsw_to_cic18` map `Infilteration` (`93,063` rows) as Reconnaissance; `hikari_21_to_22_longitudinal` maps `Bruteforce`, `Bruteforce-XML`, and `XMRIGCC CryptoMiner` (NOT Probing!), and includes `Background` (`2,182` rows) as benign in 2021 only (absent in 2022). | Plus **scale shift without flip** on `unsw_to_cic`: CIC17 benign median (`308 B`, `4 pkts`) lies *below* UNSW attack median (`918 B`, `16 pkts`), causing `unsw_to_cic` RF `ROC = 0.1217`. And `hikari_21_to_22_longitudinal` 11-SI Autoencoder (`0.1265`) has higher reconstruction error on drifted 2022 benign flows. |

---

## 2. Clean-Environment Headline Reproduction

Environment: `venv/bin/python` (Python `3.14.4`, pinned `requirements.txt`: `numpy 2.3.5`, `pandas 2.3.3`, `scipy 1.16.3`, `scikit-learn 1.7.2`, `xgboost 3.0.4`, `lightgbm 4.7.0`, `catboost 1.2.10`, `torch 2.15.0+cpu`, `pyarrow 26.0.0`, `matplotlib 3.10.7+dfsg1`).

**Result: `8 / 8` headline cells reproduced to exact `Δ = 0.0000`:**

| Cohort | Schema | Model | Seeds | Reproduced MCC (Saved) | Reproduced ROC (Saved) | Status |
|---|---|---|---|---|---|---|
| `time_wise` | `5_core` | `xgboost` | 10 | `+0.9756` (`+0.9756`) | `0.9982` (`0.9982`) | **EXACT (`Δ=0.0000`)** |
| `time_wise` | `5_core` | `svm` | 1 (det.) | `+0.9781` (`+0.9781`) | `0.9977` (`0.9977`) | **EXACT (`Δ=0.0000`)** |
| `unsw_to_cic` | `5_core` | `xgboost` | 10 | `-0.3259` (`-0.3259`) | `0.3241` (`0.3241`) | **EXACT (`Δ=0.0000`)** |
| `unsw_to_cic` | `5_core` | `svm` | 1 (det.) | `+0.4733` (`+0.4733`) | `0.9968` (`0.9968`) | **EXACT (`Δ=0.0000`)** |
| `unsw_to_cic` | `11_si` | `svm` | 1 (det.) | `-0.1085` (`-0.1085`) | `0.4731` (`0.4731`) | **EXACT (`Δ=0.0000`)** |
| `hikari_21_to_22_longitudinal` | `11_si` | `svm` | 1 (det.) | `+0.7836` (`+0.7836`) | `0.9855` (`0.9855`) | **EXACT (`Δ=0.0000`)** |
| `hikari_21_to_22_longitudinal` | `5_core` | `xgboost` | 10 | `+0.5570` (`+0.5570`) | `0.8463` (`0.8463`) | **EXACT (`Δ=0.0000`)** |
| `host_wise_balanced` | `5_core` | `random_forest` | 10 | `+0.6186` (`+0.6186`) | `0.9001` (`0.9001`) | **EXACT (`Δ=0.0000`)** |

---

## 3. Automated Invariant Test Suite (`tests/test_stage1_invariants.py`)

Command: `venv/bin/python -m unittest tests/test_stage1_invariants.py -v`  
Result: **`Ran 13 tests in 0.791s — OK (expected failures=1)`**
- **Unit conversion (6 tests):** CIC µs→s/s², HIKARI Timedelta & µs→s/s², ToN ms→s, `standardize_units` hints, CIC/HIKARI `iat/(dur/pkts)` invariant (`0.8–1.4`), and **`test_unsw_iat_invariant_known_2x_bug`** (`expectedFailure`: flags UNSW `2.142×`).
- **Leakage isolation (3 tests):** Feature lists exclude metadata/labels; zero IP overlap in `time_wise_ip_disjoint`, `host_wise`, `host_wise_balanced`; `compute_psri_data_profile` produces identical outputs with/without `label` column.
- **Label matching (2 tests):** All 28 cohorts × `{train, val, test}` have strictly `{0, 1}` labels and zero NaN/Inf in `FEATURES_5_CORE`; `BENIGN`/`Benign` alias mapping verified.
- **Duplicates (2 tests):** NF-ToN-IoT-v2 duplicate rate `> 70%` and exact conflict check; synthetic exact overlap calculation. *(Note: intra-train exact 5-core label conflicts exist: `10` in `time_wise`, `11` in `time_wise_ip_disjoint`, `12` in `host_wise`, `13` in `host_wise_balanced`, `53` in `hikari_21_to_22_longitudinal`.)*

---

## 4. Hostile Reviewer Critique — Every Weak or Unsupported Claim

If I were a strict *Computer Networks* / *IEEE S&P* / *USENIX Security* reviewer, I would raise these **10 major objections** right now:

1. **Fatal bug in UNSW-NB15 `flow_interval_mean` (E1):** *"Your paper claims 'standardized SI units' across 5 corpora, yet `map_unsw_df` averages per-direction `(sinpkt+dinpkt)/2`, inflating bidirectional IAT by `2.14×` on 93.85% of flows. Every UNSW transfer result is confounded by your own mapping bug — fix it and re-run before claiming cross-exporter transfer failure."*
2. **Invalid Task 1 subset — Recon→DDoS and capture-source confounding (E5):** *"A third of your IoT-23 external validation (`iot23_cap34_dos`, 72/216 obs) trains Reconnaissance models on DDoS targets, and mixes benign flows from Honeypot-4-1 and Capture-20-1 with attack flows from Capture-34-1 (1 attacker IP). Drop or replace `cap34_dos` with matched DoS sources and isolate captures!"*
3. **`PSRI_PF` is NOT justified as a headline contribution:** *"Your own pre-registered paired bootstrap shows `PSRI_PF` ties MMD on existing data (`Δ = +0.0029`, `p = 0.781` pooled; `0.0000` on HIKARI) and loses to MMD, KS, and C2ST on external IoT-23 `5_core` (`0.5615` vs `0.6484`). Cut `PSRI_PF` as a novel detector claim and keep it in the supplement as a negative result."*
4. **`PSRI_PF` gating ≈ MMD gating (Task 2):** *"Over 5 partitions × 5 seeds (1,500 cells), `psri_pf_coral` (`0.1070` MCC, `21.19%` CatFail at 90% coverage) is statistically indistinguishable from `mmd_gated` (`0.1027` MCC, `21.40%` CatFail at 100% coverage). Why add PSRI's complexity when MMD achieves the same safety with full coverage?"*
5. **Same-attack-label != same-traffic-distribution (E3, E4, E6):** *"You pool `CIC17 PortScan`, `CIC18 Infilteration` (host/Dropbox infiltration!), `UNSW Reconnaissance`, `HIKARI Probing`, and `HIKARI Bruteforce/CryptoMiner` — and compare 12 KB `CIC17 DoS Hulk` against 0-byte `CIC18 DoS Hulk`! Half your 'cross-lab generalization failures' are actually taxonomy mismatches and dataset bugs (including 1-IP target captures in IoT-23!)."*
6. **Extreme single-host / single-capture concentration:** *"CIC-IDS-2017 PortScan has 1 attacker IP (`N_eff = 5.93`); DoS Time-Wise has 1 attacker IP; IoT-23 Cap-1 has 99.93% flows from 1 IP and 96.4% exact duplicates. Your '28 cohorts' are massively pseudoreplicated — effective independent experiments are closer to 4–5 lab pairs, not 28."*
7. **Missing `map_ton_iot_df` unwrapping in primary pipeline:** *"You discovered a 32-bit wraparound bug in NF-ToN-IoT-v2, yet your primary benchmark leaves it un-unwrapped and only tests unwrapping in an appendix ablation. Why wasn't the fix applied upstream?"*
8. **Adaptation benchmark still uses target-label-stratified 50/50 split & single `train.parquet` subsample:** *"Every cohort trains on one fixed `seed=42` subsample (≤12k rows) and stratifies the adaptation/eval split by `y`. In Task 2 you ran 5 partitions × 5 seeds — make that the primary protocol, and report unstratified splits."*
9. **Novelty gap vs. existing exporter/audit literature (Stage 2 preview):** *"Without running **same-raw-PCAP, multi-extractor** comparisons (e.g. CICFlowMeter vs Zeek vs NFStream/Argus on the *exact same* PCAPs across multiple labs), you still confound *capture lab* differences with *extractor implementation* differences. That is precisely what Stages 3–4 must isolate!"*
10. **Paper bloat & camera-ready cleanliness:** *"9 models × 10 seeds × 28 cohorts × 113 pages obscures one crisp scientific message. Cut to 1 sharp research question, ≤3 contributions, 2–3 models, 20–25 pages, and fix all placeholder metadata and AI-use disclosures."*

---

**STOP GATE:** Stage 1 is complete and committed on `stage1-audit-and-errors`. Awaiting your approval to proceed to **Stage 2 (novelty check against HERA, flowlint, and same-exporter re-extraction / exporter-effects / dataset-auditing literature)**.
