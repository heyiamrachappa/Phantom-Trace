# PhantomTrace — Complete Detailed Report of Stages 1–5

**Branch:** `stage1-audit-and-errors` (HEAD `27cf793`, branched from `journal-strengthening-v9`; **not** merged or pushed to `main`)  
**Environment:** Python `3.14.4` (`venv/bin/python`), pinned `requirements.txt` (`numpy 2.3.5`, `pandas 2.3.3`, `scipy 1.16.3`, `scikit-learn 1.7.2`, `xgboost 3.0.4`, `lightgbm 4.7.0`, `catboost 1.2.10`, `torch 2.15.0+cpu`, `pyarrow 26.0.0`, `matplotlib 3.10.7+dfsg1`, `python-docx 1.2.0`)

---

## Git Commit Trail

| Commit | Stage | Summary |
|---|---|---|
| `d5c0cb9` | Pre-reg (V9) | Frozen external validation protocol (`configs/external_validation_protocol.yaml`) |
| `2466c85` | Task 5 (V9) | `log1p` scaling baseline & DoS/DDoS stratified IP-cluster CIs |
| `50b084b` | Task 4 (V9) | Exact PCAP payload vs. IP byte ablation & 40 B/pkt header-offset estimate |
| `b9758a3` | Task 2 (V9) | Multi-partition adaptation across 5 target partitions × 5 model seeds (`1,500` cells) |
| `4808b19` | Tasks 1 & 3 (V9) | Frozen CTU Prague IoT-23 external validation & paired bootstrap PSRI comparison |
| `ecb3ed0` | V9 | `CHANGES.md` summarizing V9 results, claims, and reproduction |
| `2c5c743` | Stretch (V9) | Frozen Rank-ECDF CORAL & 2-GMM cutoff on existing data |
| `e78089e` | **Stage 1** | Error audit, `ROC < 0.20` diagnosis, headline reproduction, invariant tests, hostile review |
| `e97b328` | **Stage 2** | Novelty check vs. HERA / `flowlint` / exporter studies + frozen Stage 3 protocol |
| `c941790` | **Stage 3** | Pure-Python libpcap+pcapng extractors, 2-lab × 2-extractor × 2-model pilot + frozen Stage 4 protocol |
| `07898dd` | **Stage 4** | 3×3 lab × extractor matrix, 9 single-variable ablations, controls, small-label audit, low-prevalence alerts, stretch-goal test |
| `27cf793` | **Stage 5** | 5 redrawn 300-DPI PNG/PDF figures, V10 main & supplement `.docx` builder, `CLAIM_TO_FILE_MAP.md`, updated `CHANGES.md` |

---

## Stage 1 — Find Errors, Reproduce Headlines & Hostile Review (`e78089e`)

**Files:** [STAGE1_AUDIT_REPORT.md](file:///home/spidey/PROJECTS/Phantom-Trace/STAGE1_AUDIT_REPORT.md) | [stage1_reproduce_and_audit.py](file:///home/spidey/PROJECTS/Phantom-Trace/experiments/stage1_reproduce_and_audit.py) | [stage1_audit_results.json](file:///home/spidey/PROJECTS/Phantom-Trace/results/audit/stage1_audit_results.json) | [test_stage1_invariants.py](file:///home/spidey/PROJECTS/Phantom-Trace/tests/test_stage1_invariants.py)

### 1.1 Complete `ROC AUC < 0.20` Scan (`148` entries)
Breakdown by source artifact:
- `v9_external_iot23_validation.json`: `59`
- `primary_benchmark.json`: `30`
- `v9_byte_definition_ablation.json:ip_bytes`: `25`
- `v9_byte_definition_ablation.json:payload_bytes`: `23`
- `dos_cross_dataset.json`: `5`
- `unit_cleaning_dedup.json:raw_vs_cleaned_cic`: `4`
- `unit_cleaning_dedup.json:unit_ablation`: `2`

**No binary `{0, 1}` label-polarity bug** was found in `src/features.py`. Every cluster traces to **6 concrete defects/confounds**:

1. **E1 — UNSW-NB15 `flow_interval_mean` ~2× Code Bug:**
   - `src/features.py:map_unsw_df` computes `(sinpkt + dinpkt) / 2.0` (averaging two *per-direction* IATs instead of bidirectional `dur / (spkts + dpkts - 1)`).
   - Measured ratio `flow_interval_mean / (flow_duration / flow_packet_count)`: median **`2.142`**, IQR **`[2.045, 2.224]`**, **`93.85% > 1.8`**, `1.31% < 0.6` (vs. CIC17 `1.111`, CIC18 `1.071`, HIKARI21 `1.040`).
2. **E2 — CTU Prague IoT-23 Capture 1-1 Zeek vs. Exact PCAP Asymmetry (`608,524` matched flows):**
   - **UDP (`402,377` flows, `66.1%`):**
     - `payload_exact_match_pct = 0.48%` (`z_payload_zero_pct = 99.51%`, `pcap_payload_zero_pct = 0.0%`).
     - Top `zeek_payload - pcap_payload` diffs: **`-12.0` (`399,640` rows)**, `0.0` (`1,945`), `-144.0` (`479`), `-48.0` (`290`), `-3552.0` (`2`).
     - Yet **`ip_exact_match_pct = 99.88%`** and **`pkts_exact_match_pct = 99.88%`** (`0.0` diff on `401,875` rows).
     - Cause: Zeek logs `orig_bytes = 0` on 1-packet benign 12 B-payload UDP flows (and 48 B NTP flows), while exact PCAP extracts the real 12 B payload.
   - **TCP (`206,147` flows, `33.9%`):**
     - **`payload_exact_match_pct = 99.68%`** (`0.0` diff on `205,488` rows; `z_payload_zero = 95.79%`, `pcap_payload_zero = 95.74%`).
     - Yet **`ip_exact_match_pct = 8.38%`** and **`pkts_exact_match_pct = 8.38%`**.
     - Top `zeek_ip - pcap_ip` diffs: **`-120.0` (`187,965` rows, `91.2%`)**, `0.0` (`17,284`), `-60.0` (`362`), `-40.0` (`183`), `-100.0` (`71`).
     - Cause: PCAP captures 2 extra 60 B TCP SYN retransmits omitted by Zeek.
3. **E3 — Genuine Class-Conditional Inversions (`P(X|Y=1)` flips):**
   - `CIC17 PortScan` (2 pkts, `0 B`, `SrcAUC 0.017`) vs. `HIKARI-21 Probing` (23 pkts, `9,119 B`, `TgtAUC 0.857`).
   - `ToN scanning` (1 pkt, `40 B`, `SrcAUC 0.133`) vs. `IoT-23 Cap 1-1` (5 pkts, `300 B` TCP SYN scans over 1-pkt `40 B` benign UDP, `TgtAUC 0.982`).
4. **E4 — CSE-CIC-IDS2018 DoS Zero-Byte Artifact (`dos_cic17_to_cic18`):**
   - **CIC-IDS-2017 Train Medians:** `BENIGN` (`n=5,000`): `4 pkts`, `306 B`, `0.0617 s` | `DoS GoldenEye` (`n=239`): `14 pkts`, `11,990 B`, `11.8070 s` | `DoS Hulk` (`n=4,588`): `14 pkts`, `11,948 B`, `0.1630 s` | `DoS Slowhttptest` (`n=51`): `7 pkts`, `536 B`, `108.8187 s` | `DoS Slowloris` (`n=122`): `16 pkts`, `2,318 B`, `102.6822 s`.
   - **CSE-CIC-IDS2018 Test Medians:** `Benign` (`n=60,000`): `8 pkts`, `1,286 B`, `4.3016 s`, **`0.97%` zero-byte** | `DoS attacks-Hulk` (`n=30,640`): `2 pkts`, **`0.0 B`**, `0.0132 s`, **`94.47%` zero-byte** | `DoS attacks-SlowHTTPTest` (`n=9,360`): `2 pkts`, **`0.0 B`**, `0.0000 s`, **`100.00%` zero-byte**.
5. **E5 — Cross-Attack-Class & Capture-Source Confounds (V9 Tasks 1 & 4):**
   - `iot23_cap34_dos` (DDoS) was evaluated using **Reconnaissance** source splits (`72/216` obs = 1/3 of Task 1), and mixes benign flows from `Capture-20-1` (`1,446`) + `Honeypot-4-1` (`440`) with 1-IP attack flows from `Capture-34-1` (`1,115`).
6. **E6 — Taxonomy Drift & Scale Shift:**
   - `cic17_to_cic18` / `unsw_to_cic18` label `Infilteration` (`93,063` rows) as Reconnaissance; `hikari_21_to_22_longitudinal` evaluates `Bruteforce`/`Bruteforce-XML`/`CryptoMiner` with `Background` (`2,182` rows) in 2021 only.

### 1.2 Clean-Environment Headline Reproduction (`8 / 8` Exact Match)

| Cohort | Schema | Model | Seeds | Repr. MCC | Saved MCC | ΔMCC | Repr. ROC | Saved ROC | Repr. FPR |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| `time_wise` | `5_core` | `xgboost` | 10 | `+0.9756` | `+0.9756` | `0.0000` | `0.9982` | `0.9982` | `0.0043` |
| `time_wise` | `5_core` | `svm` | 1 | `+0.9781` | `+0.9781` | `0.0000` | `0.9977` | `0.9977` | `0.0153` |
| `unsw_to_cic` | `5_core` | `xgboost` | 10 | `-0.3259` | `-0.3259` | `0.0000` | `0.3241` | `0.3241` | `0.2507` |
| `unsw_to_cic` | `5_core` | `svm` | 1 | `+0.4733` | `+0.4733` | `0.0000` | `0.9968` | `0.9968` | `0.5507` |
| `unsw_to_cic` | `11_si` | `svm` | 1 | `-0.1085` | `-0.1085` | `0.0000` | `0.4731` | `0.4731` | `0.0328` |
| `hikari_21_to_22_longitudinal` | `11_si` | `svm` | 1 | `+0.7836` | `+0.7836` | `0.0000` | `0.9855` | `0.9855` | `0.0011` |
| `hikari_21_to_22_longitudinal` | `5_core` | `xgboost` | 10 | `+0.5570` | `+0.5570` | `0.0000` | `0.8463` | `0.8463` | `0.0081` |
| `host_wise_balanced` | `5_core` | `random_forest` | 10 | `+0.6186` | `+0.6186` | `0.0000` | `0.9001` | `0.9001` | `0.2752` |

### 1.3 Invariant Test Suite (`tests/test_stage1_invariants.py`)
- **`Ran 13 tests in 0.791s — OK (expected failures=1)`**
  - Unit conversion (6): CIC µs→s/s², HIKARI Timedelta & µs→s/s², ToN ms→s, `standardize_units` hints, CIC/HIKARI `iat/(dur/pkts)` invariant, and `test_unsw_iat_invariant_known_2x_bug` (`expectedFailure`).
  - Leakage isolation (3): no metadata/labels in feature lists; zero IP overlap on `time_wise_ip_disjoint`, `host_wise`, `host_wise_balanced`; `compute_psri_data_profile` unchanged when `label` column is dropped.
  - Label matching (2): all 28 cohorts × `{train, val, test}` strictly `{0, 1}` with zero NaN/Inf; `BENIGN`/`Benign` alias mapping.
  - Duplicates (2): NF-ToN-IoT-v2 dup rate `> 70%` & intra-split conflict check (`10` `time_wise`, `11` `time_wise_ip_disjoint`, `12` `host_wise`, `13` `host_wise_balanced`, `53` `hikari_21_to_22_longitudinal`); synthetic overlap rate check.

---

## Stage 2 — Novelty Check (`e97b328`)

**File:** [STAGE2_NOVELTY_CHECK.md](file:///home/spidey/PROJECTS/Phantom-Trace/STAGE2_NOVELTY_CHECK.md)

| Prior Work (Verified) | Overlap |
|---|---|
| **Pinto et al. (ICISSP 2025)**, *"Flow Exporter Impact on Intelligent Intrusion Detection Systems"*, DOI `10.5220/0013131900003899` (`arXiv:2412.14021`); **HERA** tool | High overlap with re-extracting legacy PCAPs to fix exporter bugs and improve ML generalization. |
| **Pietikäinen (Dec 2026)**, *"flowlint: Auditing network intrusion detection datasets from the feature table alone"*, `arXiv:2612.12931` | High overlap with CSV-only exporter fingerprinting, fault detection, and fault-label correlation (15/17 dataset-flag pairs). |
| **MDPI *Future Internet* / *Sensors* exporter-provenance studies (2024–2026)** | High overlap with CICFlowMeter collapse (0.50–0.51 BA) vs. Zeek/Argus (0.72–0.87) and weak distributional-distance correlation (`r = -0.17`). |
| **Ferreira et al. (2025)**, *"Farm-flow dataset"*, *Comput. Electr. Eng.* 121:109892, DOI `10.1016/j.compeleceng.2024.109892` (Zenodo `10.5281/zenodo.10964648`) | Independent raw-PCAP capture lab (Polytechnic of Leiria, Portugal) used in Stages 3–4 (`6,985` PCAPs + Zeek-flowmeter CSVs). |

**Honest Novelty Verdict:**
- **Cut/demoted:** generic exporter-bug claims, `PSRI-PF` superiority (refuted in V9 Task 1/3), and `PSRI-PF` vs. `MMD` gating claims (tied in V9 Task 2).
- **Retained narrow novelty:** (1) single-variable causal factorial isolation of extractor choices on **identical raw PCAPs** across two independent labs, (2) verified exporter defects (ToN uint32 wraparound, IoT-23 Cap 1-1 UDP/SYN-retransmit asymmetry, UNSW 2× IAT bug, Farm-Flow row mismatch), and (3) direct comparison of small labeled target audits (`k=10..100`) vs. unlabeled shift metrics.

---

## Stage 3 — Pilot: Same Raw Captures, 2 Labs × 2 Extractors × 2 Models (`c941790`)

**Files:** [stage3_pilot_protocol.yaml](file:///home/spidey/PROJECTS/Phantom-Trace/configs/stage3_pilot_protocol.yaml) (frozen first) | [pcap_extractors.py](file:///home/spidey/PROJECTS/Phantom-Trace/src/pcap_extractors.py) | [stage3_extractor_pilot.py](file:///home/spidey/PROJECTS/Phantom-Trace/experiments/stage3_extractor_pilot.py) | [stage3_pilot_results.json](file:///home/spidey/PROJECTS/Phantom-Trace/results/stage3/stage3_pilot_results.json)

### 3.1 Dataset Stats (Extracted from Identical Raw PCAPs)

| Lab × Extractor | Total Flows | Positive Rate | Train / Val / Test | Exact 5-Core Dup% |
|---|---:|---:|---:|---:|
| `lab1_iot23__ext_a_zeek_ip` | `279,139` | `0.5016` | `10,000 / 2,000 / 20,000` | `96.12%` |
| `lab1_iot23__ext_b_cic_payload` | `285,326` | `0.5169` | `10,000 / 2,000 / 20,000` | `88.03%` |
| `lab2_farmflow__ext_a_zeek_ip` | `158,877` | `0.9683` | `10,000 / 2,000 / 20,000` | `95.14%` |
| `lab2_farmflow__ext_b_cic_payload` | `160,579` | `0.9626` | `10,000 / 2,000 / 20,000` | `95.55%` |

### 3.2 Regime Averages

| Regime | Cells | Mean MCC | Mean ROC-AUC |
|---|---:|---:|---:|
| `within_lab_same_ext` | 8 | **`+0.8513`** | **`0.9542`** |
| `same_lab_cross_ext` *(extractor changed alone!)* | 8 | **`+0.2432`** | **`0.7301`** |
| `cross_lab_same_ext` | 8 | **`-0.1455`** | **`0.3677`** |
| `cross_lab_cross_ext` | 8 | **`-0.2074`** | **`0.1476`** |

### 3.3 Full 16-Combination Pilot Matrix (5 Seeds)

| Regime | Source → Target | RF MCC / ROC | XGB MCC / ROC |
|---|---|---|---|
| `within_lab_same_ext` | `lab1:ext_a → lab1:ext_a` | `+0.9510 / 0.9808` | `+0.9515 / 0.9827` |
| `same_lab_cross_ext` | `lab1:ext_a → lab1:ext_b` | `-0.0163 / 0.9123` | `-0.0543 / 0.9224` |
| `cross_lab_same_ext` | `lab1:ext_a → lab2:ext_a` | `-0.7434 / 0.1748` | `-0.5210 / 0.2048` |
| `cross_lab_cross_ext` | `lab1:ext_a → lab2:ext_b` | `-0.2189 / 0.1456` | `-0.0490 / 0.1416` |
| `same_lab_cross_ext` | `lab1:ext_b → lab1:ext_a` | `+0.1081 / 0.4983` | `+0.1042 / 0.0847` |
| `within_lab_same_ext` | `lab1:ext_b → lab1:ext_b` | `+0.9349 / 0.9852` | `+0.9488 / 0.9913` |
| `cross_lab_cross_ext` | `lab1:ext_b → lab2:ext_a` | `-0.7117 / 0.0205` | `-0.4471 / 0.1634` |
| `cross_lab_same_ext` | `lab1:ext_b → lab2:ext_b` | `+0.0309 / 0.7796` | `+0.0325 / 0.2687` |
| `cross_lab_same_ext` | `lab2:ext_a → lab1:ext_a` | `+0.0638 / 0.5024` | `+0.0661 / 0.9402` |
| `cross_lab_cross_ext` | `lab2:ext_a → lab1:ext_b` | `-0.0397 / 0.0745` | `-0.0499 / 0.0710` |
| `within_lab_same_ext` | `lab2:ext_a → lab2:ext_a` | `+0.8161 / 0.9951` | `+0.8273 / 0.9966` |
| `same_lab_cross_ext` | `lab2:ext_a → lab2:ext_b` | `+0.3824 / 0.8637` | `+0.6928 / 0.8635` |
| `cross_lab_cross_ext` | `lab2:ext_b → lab1:ext_a` | `-0.0710 / 0.5016` | `-0.0721 / 0.0628` |
| `cross_lab_same_ext` | `lab2:ext_b → lab1:ext_b` | `-0.0440 / 0.0305` | `-0.0489 / 0.0407` |
| `same_lab_cross_ext` | `lab2:ext_b → lab2:ext_a` | `-0.0559 / 0.7028` | `+0.7848 / 0.9933` |
| `within_lab_same_ext` | `lab2:ext_b → lab2:ext_b` | `+0.6756 / 0.8332` | `+0.7051 / 0.8689` |

---

## Stage 4 — Full Multi-Extractor Study, Ablations, Controls & Small-Label Audit (`07898dd`)

**Files:** [stage4_full_study_protocol.yaml](file:///home/spidey/PROJECTS/Phantom-Trace/configs/stage4_full_study_protocol.yaml) (frozen first) | [stage4_full_study.py](file:///home/spidey/PROJECTS/Phantom-Trace/experiments/stage4_full_study.py) | [stage4_full_study_results.json](file:///home/spidey/PROJECTS/Phantom-Trace/results/stage4/stage4_full_study_results.json)

### 4.1 3×3 Lab × Extractor Matrix (`transfer-level 2,000-resample bootstrap 95% CIs`)

| Regime | Cells | Mean MCC [95% CI] | Mean ROC-AUC [95% CI] |
|---|---:|---:|---:|
| `within_lab_same_ext` | 18 | **`+0.8476`** `[+0.7994, +0.8951]` | **`0.9674`** `[0.9452, 0.9851]` |
| `same_lab_cross_ext` | 36 | **`+0.3260`** `[+0.2211, +0.4350]` | **`0.7675`** `[0.6562, 0.8654]` |
| `cross_lab_same_ext` | 36 | **`-0.0721`** `[-0.2004, +0.0568]` | **`0.3800`** `[0.2610, 0.5067]` |
| `cross_lab_cross_ext` | 72 | **`-0.1071`** `[-0.1873, -0.0280]` | **`0.3635`** `[0.2873, 0.4462]` |

### 4.2 Single-Variable Extractor Ablations (vs. `ext_a_zeek_ip` Baseline)

**Baselines (`ext_a_zeek_ip`):**
- `lab1_ctu_iot23`: RF `+0.9515` (`0.9810` ROC), XGB `+0.9517` (`0.9818` ROC), LR `+0.9189` (`0.9483` ROC)
- `lab2_farmflow`: RF `+0.7651` (`0.9968` ROC), XGB `+0.7760` (`0.9965` ROC), LR `+0.7701` (`0.9887` ROC)

| Single-Variable Change | IoT-23 RF (ΔMCC) | IoT-23 XGB (ΔMCC) | IoT-23 LR (ΔMCC) | Farm-Flow RF (ΔMCC) | Farm-Flow XGB (ΔMCC) | Farm-Flow LR (ΔMCC) |
|---|---:|---:|---:|---:|---:|---:|
| `byte_payload` (IP→Payload) | `+0.0778` (`-0.8737`) | `-0.0145` (`-0.9662`) | `+0.0723` (`-0.8466`) | `+0.1235` (`-0.6416`) | `+0.4532` (`-0.3228`) | `+0.7871` (`+0.0170`) |
| `byte_frame` (IP→Frame +14B) | `-0.8877` (`-1.8392`) | `+0.0984` (`-0.8533`) | `-0.0237` (`-0.9426`) | `+0.7045` (`-0.0606`) | `+0.7599` (`-0.0161`) | `+0.7731` (`+0.0030`) |
| `dir_unidir` (Bidir→Unidir) | `+0.9280` (`-0.0235`) | `+0.9300` (`-0.0217`) | `+0.8764` (`-0.0425`) | `+0.2828` (`-0.4823`) | `+0.3913` (`-0.3847`) | `+0.4983` (`-0.2718`) |
| `dedup_true` (exact 5-core) | `+0.6196` (`-0.3319`) | `+0.6248` (`-0.3269`) | `+0.2747` (`-0.6442`) | `+0.4622` (`-0.3029`) | `+0.4902` (`-0.2858`) | `+0.3542` (`-0.4159`) |
| `fin_split_true` | `+0.9273` (`-0.0242`) | `+0.9070` (`-0.0447`) | `+0.8763` (`-0.0426`) | `+0.7812` (`+0.0161`) | `+0.6700` (`-0.1060`) | `+0.6905` (`-0.0796`) |
| `idle_60s` (30→60s) | `+0.9509` (`-0.0006`) | `+0.9531` (`+0.0014`) | `+0.9214` (`+0.0025`) | `+0.7528` (`-0.0123`) | `+0.7520` (`-0.0240`) | `+0.7578` (`-0.0123`) |
| `idle_120s` (30→120s) | `+0.9445` (`-0.0070`) | `+0.9469` (`-0.0048`) | `+0.9305` (`+0.0116`) | `+0.7734` (`+0.0083`) | `+0.7823` (`+0.0063`) | `+0.7741` (`+0.0040`) |
| `iat_exact` (dur/pkts→Exact) | `+0.9511` (`-0.0004`) | `+0.9519` (`+0.0002`) | `+0.9197` (`+0.0008`) | `+0.7703` (`+0.0052`) | `+0.7278` (`-0.0482`) | `+0.7731` (`+0.0030`) |
| `keep_syn_retx` | `+0.9425` (`-0.0090`) | `+0.9496` (`-0.0021`) | `+0.9174` (`-0.0015`) | `+0.7651` (`+0.0000`) | `+0.7760` (`+0.0000`) | `+0.7678` (`-0.0023`) |

*(Deduplication counts: IoT-23 `244,885 → 9,295` flows, **`96.2%` duplicate**; Farm-Flow `157,873 → 6,730` flows, **`95.7%` duplicate**, prevalence `0.9745 → 0.4105`.)*

### 4.3 Controls (`ext_a_zeek_ip`)

| Transfer Pair | Shuffled XGB MCC (ROC) | Shuffled RF MCC (ROC) | Majority Dummy MCC (F1) | Single-Feature `flow_bytes` MCC (ROC) |
|---|---|---|---|---|
| `IoT-23 → IoT-23` | `+0.0222` (`0.5860`) | `+0.0080` (`0.5871`) | `0.0000` (`0.6867`) | **`+0.9133`** (`0.9262`) |
| `IoT-23 → Farm-Flow` | `+0.2020` (`0.4560`) | `+0.0284` (`0.5690`) | `0.0000` (`0.9869`) | **`-0.5038`** (`0.0123`) |
| `Farm-Flow → IoT-23` | `+0.0024` (`0.4075`) | `+0.0071` (`0.0466`) | `0.0000` (`0.6867`) | **`-0.9133`** (`0.0738`) |

### 4.4 Small Labeled Target Sample vs. Unlabeled Shift Metrics (`n=108` cross-lab cells, `92` failures)

| Detector | Type | Failure-Detection AUROC (`MCC < 0.20`) |
|---|---|---:|
| `MMD` | Unlabeled | `0.4001` |
| `rank-W1` | Unlabeled | `0.6335` |
| `PSRI-PF` | Unlabeled | `0.6539` |
| `KS` | Unlabeled | `0.7507` |
| `k = 10` target flows | Labeled (20 draws) | `0.6409 ± 0.0438` |
| `k = 25` target flows | Labeled (20 draws) | `0.6944 ± 0.0486` |
| **`k = 50` target flows** | **Labeled (20 draws)** | **`0.8048 ± 0.0614`** |
| **`k = 100` target flows** | **Labeled (20 draws)** | **`0.9700 ± 0.0173`** |

### 4.5 Low-Prevalence False-Alert Burden (`20 draws`, `ext_a_zeek_ip`, XGBoost)

| Cross-Lab Transfer | Prevalence | Alerts / 10k | FPR | Precision | MCC |
|---|---:|---:|---:|---:|---:|
| `IoT-23 → Farm-Flow` | `0.1%` | `7,616.9` | `0.7624` | `0.0000` | `-0.0547` |
| `IoT-23 → Farm-Flow` | `1.0%` | `7,553.6` | `0.7626` | `0.0005` | `-0.1674` |
| `IoT-23 → Farm-Flow` | `5.0%` | `7,273.1` | `0.7632` | `0.0031` | `-0.3517` |
| `IoT-23 → Farm-Flow` | `10.0%` | `6,899.2` | `0.7621` | `0.0058` | `-0.4683` |
| `Farm-Flow → IoT-23` | `0.1%` | `9,787.0` | `0.9787` | `0.0010` | `+0.0014` |
| `Farm-Flow → IoT-23` | `1.0%` | `9,789.3` | `0.9788` | `0.0102` | `+0.0112` |
| `Farm-Flow → IoT-23` | `5.0%` | `9,789.5` | `0.9782` | `0.0508` | `+0.0237` |
| `Farm-Flow → IoT-23` | `10.0%` | `9,800.5` | `0.9786` | `0.1014` | `+0.0318` |

### 4.6 Approved Stretch-Goal Unsupervised Methods (Single-Shot on Unseen `lab3_synth_unseen`, `n=88`: 2 benign, 86 attack)

| Transfer | Baseline RF MCC (ROC) | `Rank-ECDF+CORAL` MCC (FPR / ROC) | `2-GMM` MCC (FPR / Abstained) |
|---|---|---|---|
| `IoT-23 → lab3` | `-0.2002` (`0.0930`) | `0.0000` (`0.0000 / 0.8837`) | `-0.2002` (`0.5000 / False`) |
| `Farm-Flow → lab3` | `-0.2232` (`0.2093`) | `0.0000` (`1.0000 / 0.8140`) | `-0.2232` (`1.0000 / False`) |

*(Note: `Rank-ECDF+CORAL` substantially improved ranking ROC-AUC from `0.093/0.209` to `0.884/0.814`, yet still collapsed to constant predictions at `p ≥ 0.50` (`MCC = 0.0000`). Both methods are reported honestly as negative results in the Supplement.)*

---

## Stage 5 — Tightening, Figures, Deliverables & Claim Map (`27cf793`)

- **5 Redrawn 300-DPI Figures (PNG + PDF)** in `results/figures_v10/` via [make_v10_figures.py](file:///home/spidey/PROJECTS/Phantom-Trace/scripts/make_v10_figures.py):
  - `fig1_extractor_vs_lab` (visually checked)
  - `fig2_single_var_ablations` (visually checked)
  - `fig3_small_label_vs_unlabeled` (visually checked)
  - `fig4_low_prevalence_alerts`
  - `fig5_supplement_psri_adaptation`
- **Tightened `.docx` Deliverables** via [build_v10_docx.py](file:///home/spidey/PROJECTS/Phantom-Trace/scripts/build_v10_docx.py) (all numbers pulled dynamically from JSONs; `scripts/build_paper.py` left untouched):
  - `PhantomTrace_Tightened_V10.docx` (`630 KB`, **9-page PDF** — 1 RQ, 3 contributions, 3 models, 5 Highlights programmatically verified `≤ 85` chars, sequential Elsevier `[1..21]` references, Generative AI declaration naming **Claude + Gemini/Antigravity**).
  - `PhantomTrace_Supplementary_V10.docx` (`219 KB` — negative results: `PSRI-PF` paired bootstrap, 1,500-cell adaptation portfolio, stretch-goal unseen `lab3` results, Task 4 byte-definition & Task 5 `log1p`/DoS summaries).
- **Traceability & Change Log:** [CLAIM_TO_FILE_MAP.md](file:///home/spidey/PROJECTS/Phantom-Trace/CLAIM_TO_FILE_MAP.md) | [CHANGES.md](file:///home/spidey/PROJECTS/Phantom-Trace/CHANGES.md)

---

## Remaining Open Items Before Journal Submission
1. Confirm exact co-author spelling (**`Sushmita`** vs. **`Sushmitha`** / email `sushmithamk` vs. `sushithamk`), ORCIDs, and CRediT roles.
2. Fill exact authors/DOI for **Reference `[12]`** (MDPI exporter-provenance citation).
3. Optional: acquire a **3rd independent real-world raw-PCAP capture lab** to replace the underpowered `n=88` synthetic sanity suite (`lab3_synth_unseen`).
4. Optional: push `stage1-audit-and-errors` to GitHub (currently local only; nothing merged/pushed to `main`).
