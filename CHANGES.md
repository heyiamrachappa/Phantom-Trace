# Journal Strengthening Changes (`journal-strengthening-v9`)

**Branch:** `journal-strengthening-v9` (branched from `paper-benchmark-release`; not merged or pushed to `main`)  
**Target Journal:** *Computer Networks* (Elsevier)

---

## 1. New Experimental Results (All Backed by Committed Scripts & `results/` JSONs)

### Task 1 & Task 3 — Frozen External Validation (CTU Prague IoT-23) & Paired Bootstrap
- **Frozen Protocol:** [configs/external_validation_protocol.yaml](file:///home/spidey/PROJECTS/Phantom-Trace/configs/external_validation_protocol.yaml) (committed `d5c0cb9` before running external evaluation).
- **Script:** [experiments/13_external_iot23_and_paired_bootstrap.py](file:///home/spidey/PROJECTS/Phantom-Trace/experiments/13_external_iot23_and_paired_bootstrap.py)
- **Outputs:**
  - [results/metrics/v9_iot23_pcap_verification.json](file:///home/spidey/PROJECTS/Phantom-Trace/results/metrics/v9_iot23_pcap_verification.json)
  - [results/metrics/v9_external_iot23_validation.json](file:///home/spidey/PROJECTS/Phantom-Trace/results/metrics/v9_external_iot23_validation.json)
  - [results/metrics/v9_paired_bootstrap_psri.json](file:///home/spidey/PROJECTS/Phantom-Trace/results/metrics/v9_paired_bootstrap_psri.json)
- **Existing Data Paired Bootstrap (2,000 resamples, `seed=42`):**
  - `pooled_351`: `PSRI_PF` (`0.8605`) vs. `MMD` (`0.8577`) → `Δ = +0.0029`, 95% CI `[-0.0157, +0.0208]`, `p = 0.781` (**no significant difference**). `PSRI_PF` beats `r_w1` (`+0.0292`), `KS` (`+0.0445`), `C2ST` (`+0.0832`), and `PSRI_Orig` (`+0.0339`).
  - `dedup_5core_directions_28`: `PSRI_PF` (`0.9688`) vs. `MMD` (`0.9437`) → `Δ = +0.0250`, CI `[-0.0188, +0.1000]`, `p = 0.62` (**no significant difference**). Beats `C2ST` (`+0.1000`, CI `[+0.0125, +0.2375]`); ties `r_w1`, `KS`, `PSRI_Orig`.
  - `unseen_hikari_72`: `PSRI_PF` (`0.7127`) vs. `MMD` (`0.7127`) → `Δ = 0.0000`, CI `[-0.1182, +0.1100]`, `p = 0.971` (**no significant difference**). Beats `r_w1` (`+0.1473`), `C2ST` (`+0.4418`), `PSRI_Orig` (`+0.3191`).
- **External CTU Prague Stratosphere Lab IoT-23 (`24` cohort-schemas × `9` models = `216` observations):**
  - `all_obs` (`n = 216`): `PSRI_PF` (`0.6084`) vs. `MMD` (`0.5542`) → `Δ = +0.0542`, CI `[-0.0342, +0.1481]` (**no significant difference**); vs. `r_w1` (`0.6305`, `Δ = -0.0222`), `KS` (`0.6299`, `Δ = -0.0216`), `PSRI_Orig` (`0.6047`, `Δ = +0.0037`), `C2ST` (`0.4815`, `Δ = +0.1268`, CI `[+0.0014, +0.2537]`).
  - `5_core_obs` (`n = 135`): `PSRI_PF` (`0.5615`) is **significantly inferior** to `MMD` (`0.6484`, `Δ = -0.0869`, CI `[-0.1693, -0.0153]`), `KS` (`0.6629`, `Δ = -0.1014`, CI `[-0.1927, -0.0205]`), and `C2ST` (`0.6122`, `Δ = -0.0507`, CI `[-0.1022, -0.0088]`).
  - `5_core_directions` (`n = 15`): `PSRI_PF` (`0.5278`) vs. `MMD` (`0.7222`) → `Δ = -0.1944`, CI `[-0.5000, +0.0278]` (**no significant difference**).
- **Verdict under Frozen Criterion:** `PSRI_PF` is **NOT superior** to MMD on either existing data or external IoT-23 data.

### Task 2 — Multi-Partition Adaptation (5 Partitions × 5 Model Seeds = 1,500 Cells)
- **Script:** [experiments/09_multi_partition_adaptation.py](file:///home/spidey/PROJECTS/Phantom-Trace/experiments/09_multi_partition_adaptation.py) (clean implementation with `--model-seed` and per-`(partition_seed, model_seed)` caching under `results/calibration/cache_multi_partition/`, as the external zip's file was absent locally).
- **Output:** [results/calibration/v9_multi_partition_adaptation.json](file:///home/spidey/PROJECTS/Phantom-Trace/results/calibration/v9_multi_partition_adaptation.json)
- **Policy Summary (cohort-level 2,000-resample 95% CIs):**
  - `none` (100% cov): MCC `0.0849` `[-0.1145, 0.3328]`, FPR `0.1240` `[0.0498, 0.1984]`, CatFail `38.67%` (580/1,500)
  - `coral` (100% cov): MCC `0.0706` `[-0.0686, 0.2547]`, FPR `0.1474` `[0.0790, 0.2164]`, CatFail `23.33%` (350/1,500)
  - `mmd_gated` (100% cov, alignment-only CORAL): MCC `0.1027` `[-0.0880, 0.3436]`, FPR `0.1205` `[0.0448, 0.1979]`, CatFail `21.40%` (321/1,500)
  - `psri_pf_coral` (90% cov, 1,350/1,500): MCC `0.1070` `[-0.0772, 0.3584]`, FPR `0.1388` `[0.0641, 0.2134]`, CatFail `21.19%` (286/1,350)
  - `psri_pf_abstain` (80% cov, 1,200/1,500): MCC `0.1138` `[-0.1388, 0.4153]`, FPR `0.1268` `[0.0454, 0.2139]`, CatFail `38.33%` (460/1,200)
- **Matched Accepted Cells (`n = 1,350`):**
  - `psri_pf_coral - none`: `ΔMCC = +0.0061 [-0.1489, +0.1358]`, `ΔCatFail = -12.89 pp [-48.15, +18.52]`
  - `psri_pf_coral - coral`: `ΔMCC = +0.0279 [0.0000, +0.0833]`, `ΔFPR = -0.0249 [-0.0728, 0.0000]`, `ΔCatFail = -4.74 pp [-12.74, 0.00]`
  - `psri_pf_coral - mmd_gated`: `ΔMCC = -0.0079 [-0.0498, +0.0465]`, `ΔFPR = +0.0050 [-0.0357, +0.0373]`, `ΔCatFail = -2.59 pp [-21.11, +10.22]`

### Task 4 — Byte-Definition Ablation (Payload vs. IP-Level Bytes)
- **Script:** [experiments/14_byte_definition_ablation.py](file:///home/spidey/PROJECTS/Phantom-Trace/experiments/14_byte_definition_ablation.py)
- **Output:** [results/ablation/v9_byte_definition_ablation.json](file:///home/spidey/PROJECTS/Phantom-Trace/results/ablation/v9_byte_definition_ablation.json)
- **Part A (Exact PCAP Re-Extraction on Matched IoT-23 Flows):** Mean `|ΔMCC|` across all 72 cells = **`0.3193`** (mean signed `ΔMCC = -0.0573`), e.g. `ton_ip_src → iot23_cap1` (`-0.9223` mean ΔMCC), `cic17_payload_src → iot23_cap1` (`+0.4140` mean ΔMCC; XGB `+0.9224`, SVM `+0.9037`), `ton_ip_src → iot23_cap34_dos` (`+0.7327` mean ΔMCC).
- **Part B (Clearly Labeled 40 B/pkt Header-Offset Estimate, No Raw PCAPs):** Mean `|ΔMCC|` across 36 cells = **`0.1385`** (mean signed `ΔMCC = +0.0685`), e.g. `unsw_ip_minus_40B_to_cic_payload` (`+0.1440` mean ΔMCC; SVM `+0.3166`).

### Task 5 — `log1p` Scaling Baseline & DoS/DDoS Stratified IP-Cluster CIs
- **Script:** [experiments/12_log1p_and_dos_cluster_cis.py](file:///home/spidey/PROJECTS/Phantom-Trace/experiments/12_log1p_and_dos_cluster_cis.py)
- **Output:** [results/ablation/v9_log1p_and_dos_cluster_cis.json](file:///home/spidey/PROJECTS/Phantom-Trace/results/ablation/v9_log1p_and_dos_cluster_cis.json)
- **`log1p` 5-Core Baseline (`66` cells):** Mean MCC `0.1338` vs. `0.1250` baseline (`Δ = +0.0088`; trees `-0.0008`, SVM/MLP `+0.0280`; `7` improved `> +0.05`, `2` worsened `< -0.05`).
- **DoS/DDoS Stratified IP-Cluster CIs:** Computed for `5/8` DoS cohorts with source IP (`dos_time_wise` `N_eff=5.08`, `dos_host_wise_balanced` `N_eff=12.77`, `dos_unsw_to_cic` `N_eff=6.47`, `dos_unsw_to_ton` `N_eff=4.23`, `dos_cic_to_ton` `N_eff=4.23`); `3/8` (`dos_cic_to_unsw`, `dos_cic17_to_cic18`, `dos_unsw_to_cic18`) lack source IPs in raw data.

---

## 2. Claims to Update in the Manuscript
1. **Contributions:** Reduce from 6 to **3 core contributions**: (1) leakage- and cluster-aware benchmark audit, (2) schema-completeness & exporter/byte-definition effects, and (3) inductive adaptation safety & abstention gating.
2. **PSRI-PF Positioning:** Remove any claim that `PSRI_PF` is superior to MMD. Report honestly that under the frozen paired-bootstrap criterion (`v9_paired_bootstrap_psri.json`), `PSRI_PF` ties MMD on existing data and is inferior on external IoT-23 `5_core` observations (`0.5615` vs. `0.6484`).
3. **Adaptation Portfolio:** Update Section 7.1 / Table 7 to report the **5-partition × 5-seed (1,500-cell)** results from `v9_multi_partition_adaptation.json` (showing `psri_pf_coral` and `mmd_gated` achieve comparable ~21% catastrophic failure rates when both use alignment-only CORAL, and abstention gating provides a safety-coverage trade-off rather than raw MCC gains).
4. **External Validation:** Add CTU Prague Stratosphere Lab **IoT-23** (`v9_external_iot23_validation.json`) as a genuinely new capture lab, and label CIC-IoT-2023 (reserved for future work) as a new dataset rather than a new lab.
5. **Byte-Definition & `log1p` / DoS CIs:** Integrate `v9_byte_definition_ablation.json` (separating exact PCAP re-extraction from the 40 B/pkt header-offset estimate) and `v9_log1p_and_dos_cluster_cis.json`.
6. **AI-Use Declaration & Citations:** Explicitly declare **Claude** and **Gemini / Antigravity** per Elsevier policy; verify sequential citation numbering `[1..N]` (`elsevier-with-titles`).

---

## 3. Tasks Not Yet Completed / Pending User Input
- **Word (`.docx`) & PDF Manuscript / Cover Letter / Highlights / Supplement Editing:** Not yet applied to `.docx` binaries (only `PhantomTrace_Final_Paper_V7.docx` / `PhantomTrace_Supplementary_V7.docx` exist in the repo root; V8 `.docx` is external). Must be updated once you confirm co-author spelling and stretch-goal approval.
- **Co-Author Spelling Question:** Neither `"Sushmita"` nor `"sushithamk"` / `"sushmithamk"` appears anywhere in the repository — please confirm the exact spelling for the manuscript.
- **Stretch Goal (2 Proposed Methods):** Awaiting your approval before developing on existing data and testing once on a second independent lab.

---

## 4. *Computer Networks* (Elsevier) Guide for Authors & Scope Check
- **Scope:** Fits *Computer Networks* (network security, intrusion detection, traffic measurement/telemetry, ML for networking).
- **Highlights:** Must be **3–5 bullets**, each **≤ 85 characters** (including spaces), avoiding jargon/acronyms.
- **Abstract:** Concise single paragraph (~**250 words** max) — V8 abstract (~230 words) fits, but needs updating for the new V9 results.
- **References:** Sequential numbering `[1], [2], ...` in order of first citation (`elsevier-with-titles` style).
- **Generative AI Declaration:** Required immediately before References naming every AI tool used (Claude, Gemini / Antigravity) and stating human author responsibility.
- **Manuscript Length / Formatting:** Current V8 PDF is 113 pages (mostly Appendix A tables) with blank/single-row spillover pages and un-filled `[ORCID Pending]` / `[Guide 1/2]` / `[Zenodo DOI: PENDING]` placeholders that must be resolved before submission.

---

## 5. Reproduction Commands
```bash
# Task 1 & Task 3: Frozen external IoT-23 validation & paired bootstrap
venv/bin/python experiments/13_external_iot23_and_paired_bootstrap.py

# Task 2: 5-partition x 5-model-seed adaptation benchmark
venv/bin/python experiments/09_multi_partition_adaptation.py

# Task 4: Exact PCAP payload vs IP bytes & 40 B/pkt header-offset estimate
venv/bin/python experiments/14_byte_definition_ablation.py

# Task 5: log1p scaling baseline & DoS/DDoS stratified IP-cluster CIs
venv/bin/python experiments/12_log1p_and_dos_cluster_cis.py
```

---

## 6. Stage 1–5 Complete Audit, Novelty Check, Multi-Extractor Study & V10 Tightening (`stage1-audit-and-errors`)

**Branch:** `stage1-audit-and-errors` (branched from `journal-strengthening-v9`; NOT merged/pushed to `main`)

### Deliverables Added
- **Stage 1 Error Audit & Tests:** [STAGE1_AUDIT_REPORT.md](file:///home/spidey/PROJECTS/Phantom-Trace/STAGE1_AUDIT_REPORT.md), `experiments/stage1_reproduce_and_audit.py`, `results/audit/stage1_audit_results.json`, `tests/test_stage1_invariants.py` (13 tests, 1 `expectedFailure` flagging UNSW 2.142x IAT bug; 8/8 headline benchmark cells reproduced `Δ = 0.0000`).
- **Stage 2 Novelty Check:** [STAGE2_NOVELTY_CHECK.md](file:///home/spidey/PROJECTS/Phantom-Trace/STAGE2_NOVELTY_CHECK.md) (verified comparison against HERA / Pinto et al. 2025, `flowlint` / Pietikäinen arXiv:2612.12931, MDPI 2024–2026 exporter studies, and Farm-Flow / Ferreira et al. 2025).
- **Stage 3 Pilot (2 real labs × 2 extractors × 2 models):** Frozen `configs/stage3_pilot_protocol.yaml`, `src/pcap_extractors.py` (pure-Python libpcap + pcapng), `experiments/stage3_extractor_pilot.py`, `results/stage3/stage3_pilot_results.json`. Changing extractor alone on identical raw PCAPs drops mean MCC `+0.8513 → +0.2432` (ROC `0.9542 → 0.7301`).
- **Stage 4 Full Study (3×3 matrix, 9 single-variable ablations, controls, small-label audit, low-prevalence alerts, stretch-goal test):** Frozen `configs/stage4_full_study_protocol.yaml`, `experiments/stage4_full_study.py`, `results/stage4/stage4_full_study_results.json`.
  - Byte definition (`ip → payload`, `ip → frame`) and flow duplication (`95.7%–96.2%`) dominate transfer variance.
  - Small labeled target sample beats all unlabeled shift metrics (`k=50: 0.8048`, `k=100: 0.9700` AUROC vs. `MMD 0.4001`, `r_w1 0.6335`, `PSRI-PF 0.6539`, `KS 0.7507`).
  - Stretch-goal negative results on unseen `lab3_synth_unseen` (`n=88`): `RankECDF+CORAL` `0.0000`, `2-GMM` `-0.2002 / -0.2232`.
- **Stage 5 Tightened Deliverables:**
  - `scripts/make_v10_figures.py` → 5 redrawn 300-DPI PNG/PDF figures in `results/figures_v10/`
  - `scripts/build_v10_docx.py` → `PhantomTrace_Tightened_V10.docx` (9-page tightened main paper, 1 RQ, 3 contributions, 3 models, ≤85-char Highlights, sequential `[1..21]` refs, AI declaration naming Claude + Gemini/Antigravity) and `PhantomTrace_Supplementary_V10.docx` (negative results: PSRI-PF, 1,500-cell adaptation, stretch methods, Task 4/5 summaries)
  - [CLAIM_TO_FILE_MAP.md](file:///home/spidey/PROJECTS/Phantom-Trace/CLAIM_TO_FILE_MAP.md)

### Tasks Still Pending User Input / Camera-Ready Verification
- Co-author spelling confirmed as **`Sushmitha`** (`sushmithamk`); confirm full email domain, remaining co-authors, roles, and ORCIDs prior to submission.
- Verify exact final DOI/authors for Reference `[12]` (MDPI exporter-provenance citation) before journal submission.
- Acquire a 3rd independent real-world raw-PCAP capture lab if you wish to replace the `n=88` synthetic sanity suite (`lab3_synth_unseen`).
- Note `.gitignore` ignores `*.docx` and `*.pdf`, so generated `.docx` files stay on disk locally without bloating git history.

### Stage 1–5 Reproduction Commands
```bash
venv/bin/python -m unittest tests/test_stage1_invariants.py -v
venv/bin/python experiments/stage1_reproduce_and_audit.py
venv/bin/python experiments/stage3_extractor_pilot.py
venv/bin/python experiments/stage4_full_study.py
venv/bin/python scripts/make_v10_figures.py
venv/bin/python scripts/build_v10_docx.py
```

---

## 7. V11 Fixes, Real Version-Pinned Tools, Strict Dedup, Disjoint Audit & 3rd Real Lab (`v11-fixes-and-real-tools`)

**Branch:** `v11-fixes-and-real-tools` (branched from `stage1-audit-and-errors`; NOT merged/pushed to `main`)  
**Full report:** [V11_FINAL_REPORT.md](file:///home/spidey/PROJECTS/Phantom-Trace/V11_FINAL_REPORT.md)

### Summary of Changes (Items 1–7)
1. **UNSW `flow_interval_mean` ~2× bug fixed & rerun** (`c3d42b7`, `6bf4ff8`): median `iat / (dur/pkts)` `2.142× → 1.059×` (now passes `test_unsw_iat_invariant_fixed_split_passes`; legacy V8 split retained as `expectedFailure`). Across **77 cohort × model cells**, **57 changed by `|ΔMCC| ≥ 0.02`** (mean `|ΔMCC| = 0.0676`, max `0.4235`, max `|ΔROC| = 0.5650`). Saved in `results/v11/v11_unsw_iat_fix_comparison.json`.
2. **Real, version-pinned extractors** (`Zeek 7.0.5` Docker, `NFStream 6.6.0`, `CICFlowMeter 0.5.0`) run on all 3 real labs (`15` Parquets, `675` cells). Uncovered upstream defects: `cicflowmeter==0.5.0` double-counts packet 1 (`exact=0.0%`, ratio `0.5×`), outputs L2 frame bytes, crashes on empty-forward flows, and uses wall-clock GC in offline mode; `NFStream 6.6.0` truncates `bidirectional_duration_ms` to integer ms (`ρ=0.402` vs Zeek, collapsing 42.5% of distinct DAPT-2020 flows). Python `src/pcap_extractors.py` validated (`ρ=1.0`, `100.0%` exact IP bytes vs Zeek) and restricted to single-setting ablations (`results/v11/v11_python_single_var_ablations.json`). Fixed Stage 4 Farm-Flow chunk+original duplication by using clean `*_original.pcap` files.
3. **Strict raw vs. pre-split deduplication** (`results/v11/v11_real_tools_study_results.json`): conflicting-label 5-core tuples dropped before global dedup; `assert == 0` cross-split overlap verified on all 15 datasets.
   - `within_lab`: `+0.8707` raw (`0.0%` CatFail) → `+0.7261` dedup (`13.3%` CatFail)
   - `same_lab_cross_tool`: `+0.5905` raw (`13.9%` CatFail) → `+0.5286` dedup (`27.2%` CatFail)
   - `cross_lab_same_tool`: `-0.1756` raw (`57.8%` CatFail) → `+0.0276` dedup (`51.1%` CatFail)
   - `cross_lab_cross_tool`: `-0.1338` raw (`61.7%` CatFail) → `+0.0408` dedup (`51.4%` CatFail)
4. **Capture-disjoint / time-disjoint small-label audit** (`n=900`): `labeled_k10` achieves **`0.8613` AUROC** dedup (`0.7888` raw) vs unlabeled `MMD 0.4765`, `KS 0.5205`, `rank-W1 0.4794`, `PSRI-PF 0.4723` (raw: `0.2831–0.5322`).
5. **Reversal diagnosis** (`results/v11/v11_reversal_diagnosis.json`, 90 records): large negative MCCs (`-0.67` to `-0.88`) stem from benign/attack class-size inversions across labs (e.g., all 5/5 features flip between CTU IoT-23 and Farm-Flow) compounded by payload-vs-IP byte shifts.
6. **Third real lab added & synthetic lab removed from all claims**: `Kitsune OS Scan` rejected after inspection (only `51` benign Zeek flows / `6` unique 5-tuples). Replaced with **`DAPT-2020`** (Arizona State University, USA — `10,659–11,684` real flows, `~70%` benign / `~30%` attack). **`lab3_synth_unseen` (`data/synthetic/pcaps/`) removed from all V11 claims.**
7. **Git-timestamp protocol audit & STOP-gate disclosure**: all protocol YAMLs (`d5c0cb9`, `e97b328`, `c941790`, `c3d42b7`, `d65247b`) committed strictly before their experiment result commits; Stage 1 STOP waited for user approval, while Stages 2/3/4 STOPs proceeded continuously under the user's blanket `"ok caryy on with all the stages"` reply.

### V11 Reproduction Commands
```bash
venv/bin/python -m unittest tests/test_stage1_invariants.py -v
venv/bin/python -u experiments/v11_fix_unsw_rerun.py
venv_tools/bin/python -u experiments/v11_extract_real_tools.py --validate --labs lab1_ctu_iot23 lab2_farmflow lab3_dapt2020_asu --workers 6
venv/bin/python -u experiments/v11_real_tools_study.py
venv/bin/python -u experiments/v11_python_ablations.py
```
