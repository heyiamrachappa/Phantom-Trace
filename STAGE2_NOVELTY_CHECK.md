# Stage 2: Novelty Check Against Exporter-Effect, Re-Extraction, and Auditing Literature

**Branch:** `stage1-audit-and-errors`  
**Verification rule:** Every citation below was verified via web search in this session; no unverified citations or numbers are invented.

---

## 1. Comparison With Closest Prior Work

| Paper (Verified) | What It Already Covers | Overlap With PhantomTrace |
|---|---|---|
| **Pinto et al. (2025)**, *"Flow Exporter Impact on Intelligent Intrusion Detection Systems"*, ICISSP 2025, DOI `10.5220/0013131900003899` (arXiv:`2412.14021`); **HERA** tool (arXiv, Jan 2025) | Re-extracts raw PCAPs from benchmarks (e.g., UNSW-NB15, CIC-IDS2017) using **HERA** to fix legacy exporter errors (timestamps, duplicates, flow construction); shows ML models (RF, XGB, LGBM, EBM) trained on re-extracted features consistently outperform legacy-exporter CSVs. | **HIGH overlap** with our exporter-defect finding and claim that legacy CSVs distort ML metrics. Also supersedes any claim to be first to re-extract PCAPs to fix exporter bugs. |
| **Pietikäinen (Dec 2026)**, *"flowlint: Auditing network intrusion detection datasets from the feature table alone"*, arXiv:`2612.12931` | Automated feature-table linter (`flowlint`) needing **zero PCAPs**; fingerprints extractor version/family, detects capture/extractor faults & spreadsheet/pandas post-processing, tests fault-vs-label correlation across 7 datasets (**15/17** dataset-flag pairs show fault alignment with attack labels), and reproduces CIC-IDS2017 split-FIN findings. | **HIGH overlap** with our dataset-auditing, header/post-processing defect detection, and fault-label correlation checks (including Raw vs. Cleaned CIC-IDS2017). |
| **MDPI *Future Internet* / *Sensors* exporter-effect studies (2024–2026)** | Show that flow exporter provenance (CICFlowMeter vs. Zeek vs. Argus across CICIoT2023, TON_IoT, Bot-IoT) acts as an upstream confounder: Zeek/Argus maintain **0.72–0.87** balanced accuracy cross-dataset while CICFlowMeter collapses to **0.50–0.51** due to directional heuristics reducing feature variance; aggregate distributional distance correlates weakly with transfer (`r = -0.17`). | **HIGH overlap** with our core finding that exporter provenance drives cross-dataset collapse and that aggregate distributional distance fails to reliably predict transfer across unseen labs. |
| **Ferreira et al. (2025)**, *"Farm-flow dataset: Intrusion detection in smart agriculture based on network flows"*, *Computers and Electrical Engineering* 121:109892, DOI `10.1016/j.compeleceng.2024.109892` (Zenodo `10.5281/zenodo.10964648`) | Releases smart-agriculture IoT dataset with both **raw PCAPs (6,985 files)** and Zeek-based flowmeter CSVs across benign + attack classes (`Port_Scanning`, `BotNet_DDOS`, `HTTP_Flood`, `TCP_Flood`, `UDP_Flood`, `ICMP_Flood`, `MQTT_Flood`, `Arp_Spoofing`). | Provides an **independent raw-PCAP capture lab** (Polytechnic of Leiria, Portugal) alongside **CTU Prague IoT-23** for our controlled multi-extractor experiments (Stages 3–4). |

---

## 2. Honest Verdict: What Is Still New (and What Is NOT)

### NO LONGER NOVEL (Cut or Demote to Background / Sanity Check)
1. *"Legacy NIDS CSVs have exporter bugs, duplicates, and timestamp defects"* → Thoroughly established by Engelen et al. (2021), **HERA** (Pinto et al., 2025), and **flowlint** (Pietikäinen, 2026).
2. *"CICFlowMeter-based models degrade cross-dataset relative to Zeek/Argus"* → Already shown in 2024–2026 exporter-provenance benchmarks.
3. *"Unlabeled distributional-distance risk score (`PSRI_PF`) outperforms MMD"* → **Refuted empirically** by our own frozen Task 1/3 paired bootstrap (`Δ = +0.0029`, `p = 0.781` on existing data; inferior on external IoT-23 `5_core`: `0.5615` vs. `0.6484`). Must be demoted to a supplement negative result.
4. *"6-way/10-policy `PSRI_PF` gating outperforms simple MMD gating"* → **Not supported** by Task 2 (1,500 cells: `psri_pf_coral` `21.19%` CatFail @ 90% cov vs. `mmd_gated` `21.40%` CatFail @ 100% cov).

### WHAT IS GENUINELY STILL NEW (Narrow, Defensible Journal Contribution)
1. **Single-variable causal factorial isolation of extractor choices on the *exact same* raw PCAPs across independent labs:** Rather than only comparing legacy tool A vs. replacement tool B (HERA) or linting feature tables post-hoc (flowlint), vary **one extractor parameter at a time** — *byte definition (payload vs. IP), flow timeout, first-packet/retransmit handling, and deduplication* — on identical raw PCAPs across multiple independent capture labs (**CTU Prague IoT-23** and **Polytechnic of Leiria Farm-Flow**), separating **pure extractor variance** from **lab/traffic variance**.
2. **Concrete, previously under-documented exporter-defect evidence with exact PCAP-vs-exporter verification:**
   - **NF-ToN-IoT-v2 unsigned 32-bit duration wraparound** (`[4,175,393, 4,294,966]` ms, `87.3%` benign / `99.4%` DDoS matching `4,294,967 - max(DURATION_IN, DURATION_OUT)` within ±1 ms).
   - **CTU Prague IoT-23 Capture 1-1 Zeek asymmetry** (399,640 benign 12 B-payload UDP flows logged as `orig_bytes=0`, plus 187,965 TCP SYN-scan flows with 2 extra 60 B retransmits omitted by Zeek).
   - **Farm-Flow internal `conn.log` vs. `flowmeter` disagreement** inside single CSV rows (`orig_pkts=1, resp_pkts=0` vs. `fwd_pkts_tot=1, bwd_pkts_tot=1`).
   - **Exact 2× UNSW `sinpkt/dinpkt` mapping audit** (showing how easily naive SI mapping introduces silent 2× IAT bias across papers).
3. **Operational low-prevalence safety & small-labeled-target-sample sanity check:** Quantifying whether a *tiny labeled target sample* outperforms purely unlabeled shift indices (`PSRI_PF`, `MMD`, `KS`, `C2ST`) at detecting unsafe cross-network deployment before alert floods (`0.1%–10%` attack rates), with capture/transfer-level resampling instead of flow-level pseudoreplication.

---

## 3. Practical Implication for Stages 3–5
**Little of the original V8 "PSRI-PF + 28-cohort" framing remains novel after HERA and flowlint.** The strongest, honest, publishable paper narrows sharply to **one crisp research question**:

> **RQ:** *On identical raw captures across independent labs, how much of cross-network NIDS transfer failure is caused by controllable flow-extractor design choices (byte accounting, timeout, retransmit/direction handling, deduplication) versus genuine cross-lab traffic shift — and can a tiny labeled target sample detect unsafe deployment more reliably than unlabeled shift metrics?*
