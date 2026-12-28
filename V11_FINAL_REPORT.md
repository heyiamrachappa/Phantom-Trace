# PhantomTrace V11 — Fixes, Real-Tool Verification & Third Real Lab Report

**Branch:** `v11-fixes-and-real-tools`  
**Frozen protocol:** [`configs/v11_real_tools_protocol.yaml`](configs/v11_real_tools_protocol.yaml) (commit `c3d42b7`, `2026-12-28 09:55:30 +0530`)  
**Lab 3 amendment:** [`configs/v11_lab3_amendment.yaml`](configs/v11_lab3_amendment.yaml) (commit `d65247b`, `2026-12-28 10:22:49 +0530`)  
**Synthetic lab status:** `lab3_synth_unseen` (`data/synthetic/pcaps/`) is **removed from all V11 claims**.

---

## 1. UNSW `flow_interval_mean` ~2× Bug Fix & Full Rerun

- **Root cause:** `src/features.py:map_unsw_df` previously averaged per-direction inter-arrival times `(sinpkt + dinpkt) / 2.0 / 1000.0`, producing median `iat / (dur / pkts) = 2.142×` (`93.85% > 1.8`).
- **Fix (commit `c3d42b7`):** Replaced with `np.where(total_pkts >= 2, out["flow_duration"] / np.maximum(total_pkts - 1.0, 1.0), 0.0)`.
- **Invariant verification:** `OLD = 2.142× → NEW = 1.059×` (now matches CIC-IDS-2017 `1.111×`, CIC-2018 `1.071×`, HIKARI-2021 `1.040×`). Passes `test_unsw_iat_invariant_fixed_split_passes` in [`tests/test_stage1_invariants.py`](tests/test_stage1_invariants.py) (`14` tests run, `13` pass, `1` legacy `expectedFailure` documenting the frozen pre-fix V8 split retained untouched for provenance).
- **Impact across 77 rerun cohort × model cells** ([`results/v11/v11_unsw_iat_fix_comparison.json`](results/v11/v11_unsw_iat_fix_comparison.json); 9 UNSW cohorts × 7 CPU-feasible models — `autoencoder`/`ft_transformer` excluded due to CPU runtime):
  - **57 / 77 cells** changed by `|ΔMCC| ≥ 0.02`.
  - Mean `|ΔMCC| = 0.0676`, max `|ΔMCC| = 0.4235`.
  - Mean `|ΔROC-AUC| = 0.0508`, max `|ΔROC-AUC| = 0.5650`.
  - **Largest improvements:** `dos_unsw_to_cic18__5_core` CatBoost (`-0.3585 → +0.0313`, `+0.3898`), `dos_unsw_to_ton__5_core` LightGBM (`+0.3000 → +0.6301`, `+0.3301`), `dos_unsw_to_cic18__5_core` RF (`-0.0085 → +0.2518`, `+0.2603`), `dos_unsw_to_cic__5_core` LightGBM (`-0.0849 → +0.1333`, `+0.2182`), `dos_unsw_to_ton__5_core` XGB (`+0.3041 → +0.4880`, `+0.1839`).
  - **Largest regressions (negative results reported as-is):** `dos_unsw_to_cic18__5_core` SVM (`+0.0724 → -0.3511`, **`-0.4235`**), `unsw_to_cic__5_core` MLP (`-0.0819 → -0.4026`, **`-0.3207`**), `dos_unsw_to_cic18__5_core` LightGBM (`-0.0762 → -0.3747`, **`-0.2985`**), `unsw_to_cic__11_si` MLP (`-0.2359 → -0.4061`, **`-0.1702`**, ROC **`-0.5650`**).
- **Fixed split copies:** saved under `data/mapped/unsw_fixed_splits/`.

---

## 2. Real, Version-Pinned Tool Study & Python Validator Check

### 2.1 Pinned External Tools
- **Zeek `7.0.5`** (`docker.io/zeek/zeek:7.0.5`, digest `sha256:e91c03763aaa9f6ca5c9baaa1a868373c3e06422df8cd50977019c59b23905c3`): outputs both `zeek_7_0_5_ip` (`orig_ip_bytes + resp_ip_bytes`) and `zeek_7_0_5_payload` (`orig_bytes + resp_bytes`).
- **NFStream `6.6.0`** (`venv_tools/`): outputs both `nfstream_6_6_0_frame` (default `accounting_mode=0`, L2 frame bytes) and `nfstream_6_6_0_ip` (`accounting_mode=1`, IP bytes).
- **CICFlowMeter `0.5.0`** (`venv_tools/`): outputs `totlen_fwd_pkts + totlen_bwd_pkts` (**empirically verified = L2 frame bytes `len(packet)`, not L4 payload**).

### 2.2 Real-World Upstream Tool Bugs/Quirks Uncovered
Saved in [`results/v11/v11_python_validator_check.json`](results/v11/v11_python_validator_check.json) (validation PCAP: `data/external/farmflow/originals/08_2022_PortScan.pcap`):
1. **`cicflowmeter==0.5.0` double-counts packet 1 of every flow** (`Flow.__init__` and `FlowSession.process` both call `add_packet`; `exact_match_pct = 0.0%`, median ratio `0.500×` vs Zeek/NFStream on `flow_packet_count` and `flow_bytes`). Left **unmodified** in extraction so results reflect the real published tool.
2. **`cicflowmeter==0.5.0` CLI bug:** omitting `--fields` raises `AttributeError: 'bool' object has no attribute 'split'` (bypassed via Python API).
3. **`cicflowmeter==0.5.0` empty-forward crash:** expired-reverse flows raise `ValueError: min() iterable argument is empty` in `get_min_forward_header_bytes()` (unused header field only; guarded via `safe_min` returning `0`, exact hit counts logged — `0` hits across all 3 labs).
4. **`cicflowmeter==0.5.0` offline wall-clock GC & quadratic sweep:** `AsyncSniffer` runs a 1 s wall-clock GC thread against historical packet timestamps (bypassed via direct `FlowSession.process` + `flush_flows`); quadratic `O(N_flows × N_pkts)` scan replaced with a verified bit-for-bit identical `O(log N)` min-heap (`EXACT 100.00% BIT-FOR-BIT MATCH: True`).
5. **`NFStream 6.6.0` integer-millisecond truncation:** `bidirectional_duration_ms` truncates sub-ms flows to `0`, dropping duration/IAT Spearman `ρ` vs Zeek `7.0.5` to **`0.402`** (`exact_match = 78.4%`, `p95_abs_err = 0.323 ms`) and collapsing **42.5%** of distinct flows on DAPT-2020 into duplicate 5-core tuples.

### 2.3 Validation of `src/pcap_extractors.py` (Single-Setting Ablations Only)
| Comparison (`08_2022_PortScan.pcap`) | Matched 1:1 | `flow_bytes` `ρ` (Exact %) | `flow_pkts` `ρ` (Exact %) | `flow_duration` `ρ` (Exact %) | `flow_iat` `ρ` (Exact %) |
|---|---:|---:|---:|---:|---:|
| Python vs Zeek `7.0.5` (IP) | 4,625 | `1.0` (`100.0%`) | `1.0` (`100.0%`) | `0.999999` (`99.94%`) | `0.999999` (`99.94%`) |
| Python vs Zeek `7.0.5` (payload) | 4,625 | `1.0` (`99.98%`) | `1.0` (`100.0%`) | `0.999999` (`99.94%`) | `0.999999` (`99.94%`) |
| Python vs NFStream `6.6.0` (frame) | 4,656 | `1.0` (`100.0%`) | `1.0` (`100.0%`) | `0.4275` (`78.37%`) | `0.4262` (`78.37%`) |
| Python vs NFStream `6.6.0` (IP) | 4,656 | `1.0` (`100.0%`) | `1.0` (`100.0%`) | `0.4275` (`78.37%`) | `0.4262` (`78.37%`) |
| Python vs CICFlowMeter `0.5.0` (frame) | 4,646 | `1.0` (`0.0%`, 2× pkt-1 bug) | `1.0` (`0.0%`, +1 pkt bug) | `0.999999` (`100.0%`) | `0.999948` (`77.96%`) |

### 2.4 Real-Tool Dataset Counts (3 Real Independent Labs, Clean Sources)
Saved in [`results/v11/v11_real_tool_extraction_summary.json`](results/v11/v11_real_tool_extraction_summary.json). **Farm-Flow duplicate bug fixed:** Stage 4 accidentally extracted both 5 s chunks and `*_original.pcap` aggregates; V11 uses **exclusively** the 4 continuous `*_original.pcap` files.

| Lab (Country) | Tool | Flows | Benign | Attack | Unique 5-core | % Unique | Raw `train→test` 5-core overlap |
|---|---|---:|---:|---:|---:|---:|---:|
| CTU IoT-23 (Czechia) | `zeek_7_0_5_ip` | 1,139,683 | 454,905 | 684,778 | 28,178 | 2.5% | `90.32%` |
| CTU IoT-23 (Czechia) | `zeek_7_0_5_payload` | 1,139,683 | 454,905 | 684,778 | 28,164 | 2.5% | `90.32%` |
| CTU IoT-23 (Czechia) | `nfstream_6_6_0_frame` | 684,849 | 420,532 | 264,317 | 9,988 | 1.5% | `97.53%` |
| CTU IoT-23 (Czechia) | `nfstream_6_6_0_ip` | 684,849 | 420,532 | 264,317 | 9,524 | 1.4% | `97.81%` |
| CTU IoT-23 (Czechia) | `cicflowmeter_0_5_0` | 687,105 | 422,780 | 264,325 | 44,485 | 6.5% | `79.02%` |
| Farm-Flow (Portugal) | `zeek_7_0_5_ip` | 80,435 | 4,297 | 76,138 | 4,689 | 5.8% | `93.35%` |
| Farm-Flow (Portugal) | `zeek_7_0_5_payload` | 80,435 | 4,297 | 76,138 | 4,655 | 5.8% | `93.53%` |
| Farm-Flow (Portugal) | `nfstream_6_6_0_frame` | 80,445 | 4,343 | 76,102 | 1,229 | 1.5% | `97.64%` |
| Farm-Flow (Portugal) | `nfstream_6_6_0_ip` | 80,445 | 4,343 | 76,102 | 1,102 | 1.4% | `97.78%` |
| Farm-Flow (Portugal) | `cicflowmeter_0_5_0` | 82,223 | 6,053 | 76,170 | 6,861 | 8.3% | `91.03%` |
| DAPT-2020 (USA) | `zeek_7_0_5_ip` | 10,659 | 7,594 | 3,065 | 9,588 | 90.0% | `12.05%` |
| DAPT-2020 (USA) | `zeek_7_0_5_payload` | 10,659 | 7,594 | 3,065 | 9,581 | 89.9% | `12.05%` |
| DAPT-2020 (USA) | `nfstream_6_6_0_frame` | 10,599 | 7,534 | 3,065 | 5,053 | 47.7% | `58.19%` |
| DAPT-2020 (USA) | `nfstream_6_6_0_ip` | 10,599 | 7,534 | 3,065 | 5,053 | 47.7% | `58.49%` |
| DAPT-2020 (USA) | `cicflowmeter_0_5_0` | 11,684 | 8,619 | 3,065 | 11,009 | 94.2% | `7.29%` |

---

## 3. Main Results: Raw vs. Strict Pre-Split Deduplication (`675` Real-Tool Cells)

Saved in [`results/v11/v11_real_tools_study_results.json`](results/v11/v11_real_tools_study_results.json).  
In `dedup` mode, conflicting-label exact 5-core tuples are dropped first, exact duplicates are removed **globally before splitting**, and `assert` checks verify **`0.0%` cross-split 5-core overlap** across `(train, val)`, `(train, test)`, and `(val, test)` for all 15 datasets.

| Transfer Category | `n` | Raw MCC [95% CI] | Raw ROC | Raw FPR | Raw CatFail | Dedup MCC [95% CI] | Dedup ROC | Dedup FPR | Dedup CatFail |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Within-lab (same tool)** | 45 | **`+0.8707`** [0.808, 0.925] | `0.958` | `0.032` | `0.0%` | **`+0.7261`** [0.656, 0.794] | `0.940` | `0.128` | `13.3%` |
| **Same-lab cross-tool** | 180 | **`+0.5905`** [0.533, 0.647] | `0.900` | `0.148` | `13.9%` | **`+0.5286`** [0.484, 0.572] | `0.867` | `0.227` | `27.2%` |
| **Cross-lab same-tool** | 90 | **`-0.1756`** [-0.278, -0.067] | `0.363` | `0.499` | `57.8%` | **`+0.0276`** [-0.036, 0.091] | `0.494` | `0.395` | `51.1%` |
| **Cross-lab cross-tool** | 360 | **`-0.1338`** [-0.185, -0.084] | `0.375` | `0.497` | `61.7%` | **`+0.0408`** [0.010, 0.073] | `0.522` | `0.383` | `51.4%` |

### Cross-Lab Same-Tool by Real Tool
| Tool | Raw MCC [95% CI] | Raw FPR | Dedup MCC [95% CI] | Dedup FPR |
|---|---:|---:|---:|---:|
| `zeek_7_0_5_ip` | `-0.2075` [-0.411, +0.001] | `0.512` | `-0.0573` [-0.142, +0.025] | `0.481` |
| `zeek_7_0_5_payload` | `-0.1054` [-0.344, +0.152] | `0.461` | `-0.0618` [-0.219, +0.110] | `0.423` |
| `nfstream_6_6_0_frame` | `-0.1847` [-0.395, +0.034] | `0.550` | `+0.0459` [-0.078, +0.184] | `0.401` |
| `nfstream_6_6_0_ip` | `-0.1164` [-0.363, +0.142] | `0.458` | `+0.0968` [-0.006, +0.222] | `0.345` |
| `cicflowmeter_0_5_0` | `-0.2640` [-0.545, +0.027] | `0.516` | `+0.1142` [-0.070, +0.298] | `0.324` |

### Key Conclusions & Negative Results
- **Exporter change alone hurts severely:** switching real tool on identical raw PCAPs drops MCC by **`-0.2802` (raw)** / **`-0.1975` (dedup)** and raises CatFail from **`0.0% → 13.9%`** (raw) / **`13.3% → 27.2%`** (dedup).
- **Lab change dominates — and matching tools does not save transfer:** `cross_lab_same_tool` (`-0.1756` raw / `+0.0276` dedup) is **not better** than `cross_lab_cross_tool` (`-0.1338` raw / `+0.0408` dedup).
- **Deduplication flips sign and exposes hidden failure:** template repetition inflates *both* within-lab MCC (`+0.8707 → +0.7261`) and cross-lab reversal magnitude (`-0.1756 → +0.0276`), while lifting within-lab CatFail from `0.0%` to `13.3%`.
- **Single-feature bytes baseline (`zeek_7_0_5_ip`)** achieves `+0.8986` (raw) / `+0.6442` (dedup) within Lab 1, yet flips to **`-0.6793` (raw) / `-0.7933` (dedup)** on Lab 2 (`ROC = 0.0032 / 0.0951`).
- **Low-prevalence false alerts (`zeek_7_0_5_ip`, RF, `p=1%`):** cross-lab precision collapses to `0.000`–`0.071` (raw) and `0.001`–`0.012` (dedup) on 5/6 pairs, generating `483`–`9,480` false alerts per 10,000 flows. Only `DAPT-2020 → CTU IoT-23` stayed low-FPR (`2`–`15` FP/10k, precision `0.196` raw / `0.438` dedup at `p=1%`).

### Validated Python Single-Setting Ablations (3 Clean Real Labs)
Saved in [`results/v11/v11_python_single_var_ablations.json`](results/v11/v11_python_single_var_ablations.json) (`packet_cap = 400k/capture` for Lab 1/2):

| Single-Setting Ablation | Raw `same_lab ΔMCC` | Dedup `same_lab ΔMCC` | Raw `cross_lab ΔMCC` | Dedup `cross_lab ΔMCC` |
|---|---:|---:|---:|---:|
| `byte_frame` | `-0.5741` | `-0.1370` | `-0.0569` | `-0.0999` |
| `byte_payload` | `-0.4595` | `-0.1851` | `+0.1339` | `-0.0166` |
| `dir_unidir` | `-0.2170` | **`-0.4111`** | `+0.0310` | **`-0.1511`** |
| `fin_split_true` | `-0.1359` | `-0.1630` | `-0.0214` | `-0.0334` |
| `keep_syn_retx` | `-0.1232` | `-0.0755` | `-0.1489` | `-0.0410` |
| `iat_exact` | `+0.0009` | `-0.0435` | `+0.0104` | `+0.0147` |
| `idle_60s` | `-0.0008` | `+0.0481` | `+0.0100` | `+0.0189` |
| `idle_120s` | `-0.0018` | `+0.0544` | `+0.0105` | `+0.0227` |

---

## 4. Capture-Disjoint & Time-Disjoint Small-Label Audit

`D_label` and `D_eval` share **zero captures** (`CTU IoT-23`: Cap-1-1 ↔ Cap-3-1; `Farm-Flow`: `08_2022` ↔ `09_2022`), **zero time overlap** (`DAPT-2020`: chronological split at median attack timestamp `t_cut = 1563330577`), and **zero duplicate 5-core rows** in `dedup` mode (pre-dedup cross-capture overlap was `57.0%–57.1%` on IoT-23, `69.0%–86.4%` on Farm-Flow, and `5.7%–9.2%` on DAPT-2020).

Across **`n = 900`** real-tool transfer × partition × model rows ([`results/v11/v11_real_tools_study_results.json`](results/v11/v11_real_tools_study_results.json)):

| Detector | Raw AUROC (`562/900` unsafe) | Dedup AUROC (`453/900` unsafe) | Dedup TPR / FPR (@ `0.5` vote) |
|---|---:|---:|---:|
| **`labeled_k10`** (10 disjoint flows) | **`0.7888`** | **`0.8613`** | `76.2%` / `17.0%` |
| **`labeled_k25`** | **`0.8204`** | **`0.8634`** | `78.6%` / `19.2%` |
| **`labeled_k50`** | **`0.8474`** | **`0.8634`** | `78.4%` / `19.2%` |
| **`labeled_k100`** | **`0.8582`** | **`0.8595`** | `80.4%` / `17.5%` |
| `mmd` (unlabeled) | `0.4670` | `0.4765` | — |
| `ks_mean` (unlabeled) | `0.2831` | `0.5205` | — |
| `rank_w1_mean` (unlabeled) | `0.5322` | `0.4794` | — |
| `psri_pf` (unlabeled) | `0.4544` | `0.4723` | — |

**Negative result confirmed:** All four unlabeled distribution-shift metrics (including `PSRI-PF`) sit at chance (`0.45–0.53` AUROC; raw KS `0.2831`). Just **`k = 10` disjoint labeled target flows** outperforms every unlabeled detector by **`+0.34 to +0.39 AUROC`**.

---

## 5. Explanation of Large MCC Reversals (Item 5)

Saved in [`results/v11/v11_reversal_diagnosis.json`](results/v11/v11_reversal_diagnosis.json) (`90` diagnosed reversal records). Large negative MCC values arise from **genuine benign/attack semantic inversions** across labs compounded by exporter byte-definition shifts:

1. **`[raw] CTU IoT-23 (NFStream frame) → Farm-Flow (CICFlowMeter 0.5.0)` — RF MCC `-0.8063`, XGB `-0.8164`, LR `-0.8064` (`ROC = 0.002–0.005`):**
   - **5/5 features flip direction:** In IoT-23, attacks are multi-packet TCP retries (`flow_bytes`: `0:60` vs `1:370`, AUC `0.981`; `flow_packet_count`: `0:1` vs `1:5`, AUC `0.975`; `flow_duration`: `0:0` vs `1:15.03 s`, AUC `0.974`). In Farm-Flow, benign traffic is long-lived MQTT while attacks are 1–2 pkt SYN scans (`flow_bytes`: `0:793` vs `1:120`, AUC `0.001`; `flow_packet_count`: `0:11` vs `1:2`, AUC `0.004`; `flow_duration`: `0:5.23 s` vs `1:0`, AUC `0.003`).
   - Result: RF predicts `p0_med = 1.000` (benign) vs `p1_med = 0.247` (attack), yielding `FPR = 96.6%`, `TPR = 3.3%`.
2. **`[raw] DAPT-2020 (Zeek IP) → Farm-Flow (Zeek payload)` — RF MCC `-0.8758`, LR `ROC = 0.0188`:**
   - DAPT-2020 attacks are HTTP web recon (`gobuster`/`Nikto`/`sqlmap`: larger & longer than DNS benign; `flow_bytes` `0:428` vs `1:2,113`, AUC `0.823`; `flow_packet_count` `0:4` vs `1:13`, AUC `0.845`). Farm-Flow attacks are zero-payload SYN probes (`flow_bytes` `0:181` vs `1:0`, AUC `0.016`; `flow_packet_count` `0:10` vs `1:1`, AUC `0.014`).
   - Result: RF outputs `p0_med = 0.76`, `p1_med = 0.48` (`FPR = 91.1%`, `TPR = 0.9%`).
3. **`[dedup] CTU IoT-23 (NFStream frame) → Farm-Flow (Zeek IP)` — RF MCC `-0.6702`, LR `-0.6680`:**
   - Same class-size inversion persists even after strict deduplication (`p0_med = 0.93`, `p1_med = 0.02`, `FPR = 94.3%`, `TPR = 25.4%`).
4. **`[raw] Farm-Flow (Zeek payload) → CTU IoT-23 (Zeek IP)` — RF MCC `-0.3788`, LR `ROC = 0.0659`:**
   - Payload-to-IP mismatch induces a **`+6.42σ` shift** in `flow_size_mean` (`src` `0:18.1` vs `1:0`, AUC `0.004` → `tgt` `0:40` vs `1:60`, AUC `0.929`). RF saturates at `p0_med = 0.9963`, `p1_med = 0.9963` (`FPR = 95.2%`).

---

## 6. Third Real Lab & Removal of Synthetic Lab

- **Rejected candidate:** `Kitsune OS Scan` (Ben-Gurion University, Israel). Exact packet-label alignment verified (`1,697,851 == 1,697,851`), but Kitsune labels packets unidirectionally (`192.168.2.7 → 192.168.2.1`: `65,564` labeled `1`; replies `192.168.2.1 → 192.168.2.7`: `65,550` labeled `0`). Zeek `7.0.5` yields `65,548` attack flows and only **`51` benign flows (`6` unique 5-tuples)** — insufficient for balanced evaluation.
- **Selected Lab 3:** **`DAPT-2020`** (Arizona State University, USA — Myneni et al., 2020). Confirmed via Zeek `http.log` that `206.207.50.50` (`gobuster/3.0.1`, `Nikto/2.1.6`, `sqlmap/1.2.7#stable`) and `184.98.36.245` (`Nmap Scripting Engine`) drive Tuesday Reconnaissance (`day2_edge.pcap`, `3,065` attack flows; `0` appearances on Monday `day1_edge.pcap`), alongside `7,594` benign Zeek flows (`10,659` total).
- **Synthetic lab deleted from claims:** `lab3_synth_unseen` (`data/synthetic/pcaps/`) is removed from all V11 protocols, experiments, claims, and tables.

---

## 7. Protocol-vs-Result Git Timestamps & STOP-Gate Disclosure (Item 7)

All timestamps directly from `git log --format="%h | %ai | %s"` (`+0530` IST):

| Artifact | Commit | Timestamp | Ordering vs Results |
|---|---|---|---|
| `configs/external_validation_protocol.yaml` | `d5c0cb9` | `2026-12-27 19:56:36` | **BEFORE** Tasks 1–5 (`20:08:56`, `01:14:06`, `02:27:02`, `02:33:30`) |
| `results/ablation/v9_log1p_and_dos_cluster_cis.json` | `2466c85` | `2026-12-27 20:08:56` | After `d5c0cb9` |
| `results/ablation/v9_byte_definition_ablation.json` | `50b084b` | `2026-12-28 01:14:06` | After `d5c0cb9` |
| `results/calibration/v9_multi_partition_adaptation.json` | `b9758a3` | `2026-12-28 02:27:02` | After `d5c0cb9` |
| `results/metrics/v9_external_iot23_validation.json` | `4808b19` | `2026-12-28 02:33:30` | After `d5c0cb9` |
| `STAGE1_AUDIT_REPORT.md` + `stage1_audit_results.json` | `e78089e` | `2026-12-28 09:17:36` | Audit stage (no prior protocol required) |
| `STAGE2_NOVELTY_CHECK.md` + **`configs/stage3_pilot_protocol.yaml`** | `e97b328` | `2026-12-28 09:28:11` | **BEFORE** Stage 3 (`09:31:21`) |
| `results/stage3/stage3_pilot_results.json` + **`configs/stage4_full_study_protocol.yaml`** | `c941790` | `2026-12-28 09:31:21` | **BEFORE** Stage 4 (`09:36:48`) |
| `results/stage4/stage4_full_study_results.json` | `07898dd` | `2026-12-28 09:36:48` | After `c941790` |
| `configs/v11_real_tools_protocol.yaml` + UNSW fix | `c3d42b7` | `2026-12-28 09:55:30` | **BEFORE** all V11 experiments |
| `configs/v11_lab3_amendment.yaml` (DAPT-2020 replacement) | `d65247b` | `2026-12-28 10:22:49` | **BEFORE** running `v11_real_tools_study.py` |

**Honest STOP-gate disclosure:**
- **Stage 1 STOP:** Honored — stopped after Stage 1 audit and waited for explicit user approval.
- **Stages 2, 3, and 4 STOPs:** **Skipped individual pauses** because the user gave blanket approval (`"ok caryy on with all the stages"`). Each protocol file (`stage3_pilot_protocol.yaml`, `stage4_full_study_protocol.yaml`) was still committed strictly before its experiment's results commit, as shown above.
- **V11:** `configs/v11_real_tools_protocol.yaml` and `configs/v11_lab3_amendment.yaml` were both committed strictly before the V11 study executed; pushing `v11-fixes-and-real-tools` and stopping here as requested.

---

## Reproduction Commands

```bash
venv/bin/python -m unittest tests/test_stage1_invariants.py -v
venv/bin/python -u experiments/v11_fix_unsw_rerun.py
venv_tools/bin/python -u experiments/v11_extract_real_tools.py --validate --labs lab1_ctu_iot23 lab2_farmflow lab3_dapt2020_asu --workers 6
venv/bin/python -u experiments/v11_real_tools_study.py
venv/bin/python -u experiments/v11_python_ablations.py
```
