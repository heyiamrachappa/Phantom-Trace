# PhantomTrace Regenerated Paper Tables (from `results/`)

### Table 3: Split Construction

| Strategy | Train N | Train Prev | Val N | Test N | Test Prev | All-Positive F1 |
| --- | --- | --- | --- | --- | --- | --- |
| time_wise | 7071 | 0.511 | 1010 | 2021 | 0.490 | 0.658 |
| unsw_to_cic | 4303 | 0.343 | 538 | 168930 | 0.941 | 0.969 |
| cic_to_unsw | 5186 | 0.505 | 916 | 5277 | 0.333 | 0.500 |
| pcap_wise | 86 | 0.826 | 16 | 168930 | 0.941 | 0.969 |
| host_wise | 70 | 0.900 | 18 | 14 | 0.357 | 0.526 |

### Table 4: Canonical Flow-Level Features & Units

| Feature | CIC-IDS-2017 | UNSW-NB15 | NF-ToN-IoT-v2 |
| --- | --- | --- | --- |
| flow_duration | Flow Duration (microseconds -> seconds (/ 1e6)) | dur (seconds) | FLOW_DURATION_MILLISECONDS / 1000 (milliseconds -> seconds) |
| flow_packet_count | Total Fwd Packets + Total Backward Packets (sum fwd+bwd packets) | spkts + dpkts (sum source + dest packets) | IN_PKTS + OUT_PKTS (sum in + out packets) |
| flow_bytes | Total Length of Fwd Packets + Total Length of Bwd Packets (sum fwd+bwd bytes) | sbytes + dbytes (sum source + dest bytes) | IN_BYTES + OUT_BYTES (sum in + out bytes) |
| flow_syn_ratio | SYN Flag Count / flow_packet_count (flag count / total packets) | state in {SYN, S0, S1} (binary indicator from connection state) | N/A (set to 0.0) |
| flow_ack_ratio | ACK Flag Count / flow_packet_count (flag count / total packets) | N/A (set to 0.0) | N/A (set to 0.0) |
| flow_rst_ratio | RST Flag Count / flow_packet_count (flag count / total packets) | state in {RST, RSTO, RSTR, RSTRH} (binary indicator from connection state) | N/A (set to 0.0) |
| flow_fin_ratio | FIN Flag Count / flow_packet_count (flag count / total packets) | N/A (set to 0.0) | N/A (set to 0.0) |
| flow_size_mean | Packet Length Mean (mean packet size (bytes)) | (sbytes + dbytes) / (spkts + dpkts) (mean bytes per packet) | flow_bytes / flow_packet_count (mean bytes per packet) |
| flow_size_var | Packet Length Variance (variance of packet sizes (B^2)) | N/A (set to 0.0) | N/A (set to 0.0) |
| flow_interval_mean | Flow IAT Mean (as-exported in microseconds) | (sintpkt + dintpkt) / 2 (as-exported in milliseconds) | flow_duration / flow_packet_count (derived mean interval in seconds) |
| flow_interval_var | Flow IAT Std^2 (as-exported in microseconds^2) | N/A (set to 0.0) | N/A (set to 0.0) |

### Table 5: Headline Forward Transfer (UNSW -> CIC)

| Model | As exported (F1 / MCC) | Units corrected (F1 / MCC) | Common-support 5 (F1 / MCC) | Unique flows F1 |
| --- | --- | --- | --- | --- |
| MLP | 0.995 / 0.918 | 0.990 / 0.818 | 0.974 / 0.394 | 0.356 |
| Random Forest | 0.516 / 0.172 | 0.982 / 0.662 | 0.982 / 0.664 | 0.053 |
| XGBoost | 0.227 / -0.072 | 0.983 / 0.662 | 0.983 / 0.687 | 0.045 |
| SVM | 0.000 / -0.029 | 0.006 / -0.049 | 0.977 / 0.498 | 0.001 |
| Isolation Forest | 0.067 / -0.203 | 0.421 / -0.036 | 0.223 / -0.344 | 0.010 |
| All-positive reference | 0.969 / 0.000 | 0.969 / 0.000 | 0.969 / 0.000 | 0.304 |

### Table 6: Temporal Holdout (time_wise)

| Model | F1 | MCC | ROC-AUC | PR-AUC | Accuracy |
| --- | --- | --- | --- | --- | --- |
| Random Forest | 0.9990 ± 0.0000 | 0.9980 ± 0.0000 | 0.9997 ± 0.0003 | 0.9997 ± 0.0003 | 0.9990 ± 0.0000 |
| XGBoost | 0.9990 ± 0.0000 | 0.9980 ± 0.0000 | 0.9999 ± 0.0000 | 0.9999 ± 0.0000 | 0.9990 ± 0.0000 |
| MLP | 0.9990 ± 0.0000 | 0.9980 ± 0.0000 | 0.9985 ± 0.0000 | 0.9991 ± 0.0000 | 0.9990 ± 0.0000 |
| SVM | 0.9976 ± 0.0002 | 0.9952 ± 0.0004 | 0.9995 ± 0.0000 | 0.9997 ± 0.0000 | 0.9976 ± 0.0002 |
| Isolation Forest | 0.9961 ± 0.0013 | 0.9923 ± 0.0025 | 0.9971 ± 0.0003 | 0.9983 ± 0.0003 | 0.9961 ± 0.0012 |
| All-positive reference | 0.658 | 0.000 | 0.500 | 0.490 | 0.490 |

### Table 07 Forward Unsw To Cic

| Model | F1 | MCC | BA | ROC-AUC | PPR |
| --- | --- | --- | --- | --- | --- |
| MLP | 0.9947 ± 0.0001 | 0.9179 | 0.9858 | 0.9825 | 0.9331 |
| Random Forest | 0.5161 ± 0.3735 | 0.1719 | 0.6395 | 0.8340 | 0.4134 |
| XGBoost | 0.2270 ± 0.0000 | -0.0719 | 0.4478 | 0.7404 | 0.1361 |
| Isolation Forest | 0.0667 ± 0.1010 | -0.2025 | 0.4533 | 0.8370 | 0.0427 |
| SVM | 0.0000 ± 0.0000 | -0.0291 | 0.4995 | 0.9917 | 0.0001 |
| All-positive reference | 0.9695 | 0.0000 | 0.5000 | 0.5000 | 1.0000 |

### Table 08 Reverse Cic To Unsw

| Model | F1 | MCC | BA | ROC-AUC | PPR |
| --- | --- | --- | --- | --- | --- |
| Random Forest | 0.0011 ± 0.0000 | 0.0195 | 0.5003 | 0.4087 | 0.0002 |
| XGBoost | 0.0011 ± 0.0000 | 0.0195 | 0.5003 | 0.6120 | 0.0002 |
| SVM | 0.0011 ± 0.0000 | 0.0195 | 0.5003 | 0.6962 | 0.0002 |
| Isolation Forest | 0.0005 ± 0.0006 | 0.0015 | 0.5000 | 0.8095 | 0.0003 |
| MLP | 0.0011 ± 0.0000 | 0.0195 | 0.5003 | 0.8330 | 0.0002 |
| All-positive reference | 0.5000 | 0.0000 | 0.5000 | 0.5000 | 1.0000 |

### Table 9: Omnibus Friedman Tests

| Strategy | F1 | MCC | ROC-AUC |
| --- | --- | --- | --- |
| unsw_to_cic | 16.80 (p = 0.0021) | 18.08 (p = 0.0012) | 19.04 (p = 0.0008) |
| cic_to_unsw | 16.00 (p = 0.0030) | 16.00 (p = 0.0030) | 18.40 (p = 0.0010) |
| time_wise | 20.00 (p = 0.0005) | 19.20 (p = 0.0007) | 17.12 (p = 0.0018) |
| pcap_wise | 14.65 (p = 0.0055) | 16.48 (p = 0.0024) | 19.36 (p = 0.0007) |
| host_wise | undefined (identical outputs) | undefined (identical outputs) | 20.00 (p = 0.0005) |

### Table 10: Feature-Unit Ablation

| Direction | Representation | RF | XGB | SVM | IF | MLP |
| --- | --- | --- | --- | --- | --- | --- |
| UNSW -> CIC | (a) Original | 0.5161 | 0.2270 | 0.0000 | 0.0667 | 0.9946 |
| UNSW -> CIC | (b) IAT-only, first pass | 0.9851 | 0.9860 | 0.0060 | 0.4465 | 0.9903 |
| UNSW -> CIC | (c) IAT mean removed | 0.9829 | 0.9802 | 0.0000 | 0.0001 | 0.9916 |
| UNSW -> CIC | (d) Complete correction | 0.9824 | 0.9830 | 0.0060 | 0.4214 | 0.9900 |
| UNSW -> CIC | (d') IF, default threshold | — | — | — | 0.9764 | — |
| CIC -> UNSW | (a) Original | 0.0011 | 0.0011 | 0.0011 | 0.0005 | 0.0011 |
| CIC -> UNSW | (b) IAT-only, first pass | 0.0011 | 0.0011 | 0.0011 | 0.0020 | 0.0974 |
| CIC -> UNSW | (c) IAT mean removed | 0.0011 | 0.0011 | 0.0000 | 0.0007 | 0.0011 |
| CIC -> UNSW | (d) Complete correction | 0.0011 | 0.0011 | 0.0011 | 0.0032 | 0.0011 |
| CIC -> UNSW | (d') IF, default threshold | — | — | — | 0.6598 | — |

### Table 11: Complete Unit-Corrected Benchmark

| Strategy | Model | F1 | MCC | BA | ROC-AUC | PPR |
| --- | --- | --- | --- | --- | --- | --- |
| unsw_to_cic | MLP | 0.9900 ± 0.0002 | 0.8179 | 0.8617 | 0.9758 | 0.9544 |
| unsw_to_cic | Random Forest | 0.9824 ± 0.0019 | 0.6618 | 0.7770 | 0.8101 | 0.9593 |
| unsw_to_cic | XGBoost | 0.9830 ± 0.0000 | 0.6617 | 0.7462 | 0.8780 | 0.9682 |
| unsw_to_cic | Isolation Forest | 0.4214 ± 0.5173 | -0.0361 | 0.4865 | 0.5568 | 0.4156 |
| unsw_to_cic | SVM | 0.0060 ± 0.0000 | -0.0487 | 0.4937 | 0.9782 | 0.0037 |
| cic_to_unsw | MLP | 0.0011 ± 0.0000 | 0.0170 | 0.5003 | 0.8330 | 0.0002 |
| cic_to_unsw | Random Forest | 0.0011 ± 0.0000 | 0.0195 | 0.5003 | 0.3724 | 0.0002 |
| cic_to_unsw | XGBoost | 0.0011 ± 0.0000 | 0.0195 | 0.5003 | 0.1871 | 0.0002 |
| cic_to_unsw | Isolation Forest | 0.0032 ± 0.0041 | 0.0127 | 0.5005 | 0.8110 | 0.0009 |
| cic_to_unsw | SVM | 0.0011 ± 0.0000 | 0.0195 | 0.5003 | 0.6945 | 0.0002 |
| pcap_wise | MLP | 0.9817 ± 0.0063 | 0.6156 | 0.7209 | 0.6520 | 0.9716 |
| pcap_wise | Random Forest | 0.9923 ± 0.0001 | 0.8630 | 0.8955 | 0.9952 | 0.9508 |
| pcap_wise | XGBoost | 0.9914 ± 0.0000 | 0.8439 | 0.8698 | 0.8698 | 0.9552 |
| pcap_wise | Isolation Forest | 0.7954 ± 0.4446 | 0.7195 | 0.8532 | 0.9986 | 0.7545 |
| pcap_wise | SVM | 0.0000 ± 0.0000 | -0.4138 | 0.4098 | 0.8094 | 0.0107 |
| time_wise | MLP | 0.9990 ± 0.0000 | 0.9980 | 0.9990 | 0.9985 | 0.4894 |
| time_wise | Random Forest | 0.9990 ± 0.0000 | 0.9980 | 0.9990 | 0.9997 | 0.4894 |
| time_wise | XGBoost | 0.9990 ± 0.0000 | 0.9980 | 0.9990 | 0.9999 | 0.4894 |
| time_wise | Isolation Forest | 0.9961 ± 0.0013 | 0.9923 | 0.9961 | 0.9971 | 0.4879 |
| time_wise | SVM | 0.9975 ± 0.0000 | 0.9951 | 0.9975 | 0.9996 | 0.4899 |

### Table 12: Duplicate & Train-Test Leakage Audit

| Strategy | Train N | Train dup. | Test N | Test dup. | Test rows also in train | Leakage |
| --- | --- | --- | --- | --- | --- | --- |
| time_wise | 7071 | 51.52% | 2021 | 41.71% | 1107 | 54.77% |
| unsw_to_cic | 4303 | 15.59% | 168930 | 93.66% | 0 | 0.00% |
| cic_to_unsw | 5186 | 48.92% | 5277 | 14.29% | 0 | 0.00% |
| pcap_wise | 86 | 90.70% | 168930 | 93.66% | 0 | 0.00% |
| host_wise | 70 | 91.43% | 14 | 78.57% | 5 | 35.71% |

### Table 13: Duplicate-Cap Analysis (UNSW -> CIC)

| Cap | Test N | Attacks | Prev. | RF | XGB | MLP | IF | SVM |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| k <= 1 (unique) | 10711 | 1921 | 0.179 | 0.0531 | 0.0447 | 0.3560 | 0.0104 | 0.0010 |
| k <= 2 | 11383 | 2276 | 0.200 | 0.0927 | 0.0641 | 0.4936 | 0.0185 | 0.0009 |
| k <= 5 | 12715 | 3180 | 0.250 | 0.1737 | 0.1071 | 0.6721 | 0.0362 | 0.0006 |
| k <= 10 | 14230 | 4498 | 0.316 | 0.2533 | 0.1546 | 0.7828 | 0.0548 | 0.0004 |
| Uncapped | 168930 | 158930 | 0.941 | 0.5161 | 0.2270 | 0.9946 | 0.0667 | 0.0000 |

### Table 14: Duplicate-Cap Analysis (time_wise & CIC -> UNSW)

| Strategy | Cap | Test N | Prev. | RF | XGB | MLP | IF | SVM |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| time_wise | k <= 1 (unique) | 1178 | 0.169 | 0.9949 | 0.9949 | 0.9949 | 0.9802 | 0.9874 |
| time_wise | k <= 2 | 1349 | 0.253 | 0.9971 | 0.9971 | 0.9971 | 0.9885 | 0.9927 |
| time_wise | k <= 5 | 1637 | 0.373 | 0.9984 | 0.9984 | 0.9984 | 0.9936 | 0.9959 |
| time_wise | k <= 10 | 1793 | 0.425 | 0.9987 | 0.9987 | 0.9987 | 0.9949 | 0.9967 |
| time_wise | Uncapped | 2021 | 0.490 | 0.9990 | 0.9990 | 0.9990 | 0.9961 | 0.9975 |
| cic_to_unsw | k <= 1 (unique) | 4523 | 0.238 | 0.0019 | 0.0019 | 0.0019 | 0.0007 | 0.0019 |
| cic_to_unsw | k <= 2 | 4615 | 0.241 | 0.0018 | 0.0018 | 0.0018 | 0.0007 | 0.0018 |
| cic_to_unsw | k <= 5 | 4686 | 0.249 | 0.0017 | 0.0017 | 0.0017 | 0.0007 | 0.0017 |
| cic_to_unsw | k <= 10 | 4752 | 0.260 | 0.0016 | 0.0016 | 0.0016 | 0.0006 | 0.0016 |
| cic_to_unsw | Uncapped | 5277 | 0.333 | 0.0011 | 0.0011 | 0.0011 | 0.0005 | 0.0011 |

### Table 15: Controlled-Prevalence Decoupling

| Model | pi=0.941 full (N=168930) | pi=0.941 unique (N=2041) | pi=0.179 unique (N=10711) | pi=0.179 full (N=12184) |
| --- | --- | --- | --- | --- |
| Random Forest | 0.5161 ± 0.3735 | 0.0867 ± 0.0475 | 0.0531 ± 0.0292 | 0.3620 ± 0.2851 |
| XGBoost | 0.2270 ± 0.0000 | 0.0838 ± 0.0000 | 0.0447 ± 0.0000 | 0.1173 ± 0.0000 |
| MLP | 0.9946 ± 0.0001 | 0.3762 ± 0.0000 | 0.3560 ± 0.0045 | 0.9501 ± 0.0087 |
| SVM | 0.0000 ± 0.0000 | 0.0010 ± 0.0000 | 0.0010 ± 0.0000 | 0.0000 ± 0.0000 |
| Isolation Forest | 0.0667 ± 0.1010 | 0.0174 ± 0.0230 | 0.0104 ± 0.0140 | 0.0431 ± 0.0677 |

### Table 16: Calibration on UNSW -> CIC (F1 / MCC)

| Model | Uncalibrated | Platt | Isotonic | Source-optimal | Prev.-adjusted (oracle) | Target-optimal (oracle) |
| --- | --- | --- | --- | --- | --- | --- |
| SVM | 0.000 / -0.029 | 0.000 / -0.029 | 0.000 / -0.029 | 0.000 / -0.029 | 0.970 / 0.000 | 0.995 / 0.924 |
| Isolation Forest | 0.000 / -0.268 | 0.000 / 0.000 | 0.000 / -0.019 | 0.110 / -0.189 | 0.970 / 0.000 | 0.989 / 0.802 |
| XGBoost | 0.227 / -0.072 | 0.227 / -0.070 | 0.227 / -0.050 | 0.227 / -0.050 | 0.979 / 0.563 | 0.985 / 0.724 |
| Random Forest | 0.516 / 0.172 | 0.130 / -0.057 | 0.065 / -0.085 | 0.065 / -0.085 | 0.970 / 0.075 | 0.987 / 0.776 |
| MLP | 0.995 / 0.917 | 0.995 / 0.917 | 0.995 / 0.917 | 0.995 / 0.917 | 0.995 / 0.915 | 0.995 / 0.920 |

### Table 17: Calibration on CIC -> UNSW

| Model | Uncal. | Platt | Isotonic | Source-opt. | Prev.-adj. | Oracle best F1 (F1 / MCC) | Oracle best MCC (F1 / MCC) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Isolation Forest | 0.0101 | 0.4866 | 0.0074 | 0.0074 | 0.0000 | 0.770 / 0.659 | 0.770 / 0.659 |
| MLP | 0.0011 | 0.0011 | 0.0011 | 0.0000 | 0.0011 | 0.778 / 0.672 | 0.778 / 0.672 |
| SVM | 0.0011 | 0.0011 | 0.0000 | 0.0000 | 0.0000 | 0.702 / 0.540 | 0.702 / 0.540 |
| XGBoost | 0.0011 | 0.0011 | 0.0011 | 0.0011 | 0.0011 | 0.595 / 0.337 | 0.547 / 0.433 |
| Random Forest | 0.0011 | 0.0011 | 0.0011 | 0.0011 | 0.0011 | 0.500 / 0.000 | 0.002 / 0.023 |

### Table 18: Third-Dataset Evaluation on NF-ToN-IoT-v2

| Source | Model | F1 | MCC | BA | ROC-AUC | PPR |
| --- | --- | --- | --- | --- | --- | --- |
| UNSW-NB15 | XGBoost | 0.7001 | 0.5865 | 0.7656 | 0.7680 | 0.2622 |
| UNSW-NB15 | MLP | 0.5750 | 0.1806 | 0.5484 | 0.3664 | 0.9269 |
| UNSW-NB15 | SVM | 0.5711 | 0.1585 | 0.5565 | 0.3583 | 0.8604 |
| UNSW-NB15 | Isolation Forest | 0.5538 | 0.0773 | 0.5230 | 0.6124 | 0.9089 |
| UNSW-NB15 | Random Forest | 0.0024 | -0.1251 | 0.4785 | 0.4723 | 0.0280 |
| CIC-IDS-2017 | Random Forest | 0.0000 | -0.0056 | 0.5000 | 0.4968 | 0.0001 |
| CIC-IDS-2017 | XGBoost | 0.0000 | -0.0056 | 0.5000 | 0.5965 | 0.0001 |
| CIC-IDS-2017 | SVM | 0.0000 | -0.0032 | 0.5000 | 0.3329 | 0.0000 |
| CIC-IDS-2017 | Isolation Forest | 0.0472 | -0.0153 | 0.4941 | 0.5154 | 0.0448 |
| CIC-IDS-2017 | MLP | 0.0000 | -0.0067 | 0.4999 | 0.4553 | 0.0001 |
| All-positive reference | — | 0.5518 | 0.0000 | 0.5000 | 0.5000 | 1.0000 |

### Table 19: Common-Support Feature Ablation (UNSW -> CIC)

| Model | 11 features (F1 / MCC) | 7 common features (F1 / MCC) | 5 core features (F1 / MCC) |
| --- | --- | --- | --- |
| Random Forest | 0.982 / 0.662 | 0.983 / 0.687 | 0.982 / 0.664 |
| XGBoost | 0.983 / 0.662 | 0.983 / 0.687 | 0.983 / 0.687 |
| SVM | 0.006 / -0.049 | 0.978 / 0.530 | 0.977 / 0.498 |
| Isolation Forest | 0.421 / -0.036 | 0.588 / 0.081 | 0.223 / -0.344 |
| MLP | 0.990 / 0.818 | 0.975 / 0.415 | 0.974 / 0.394 |
| All-positive reference | 0.970 / 0.000 | 0.970 / 0.000 | 0.970 / 0.000 |

### Table 20: Feature-Schema Sensitivity (|ΔF1| > 0.05)

| Strategy | Model | F1 (11) | F1 (20) | MCC (11) | MCC (20) |
| --- | --- | --- | --- | --- | --- |
| unsw_to_cic | Random Forest | 0.5161 | 0.0803 | 0.1719 | -0.2413 |
| unsw_to_cic | Isolation Forest | 0.0667 | 0.4427 | -0.2025 | 0.1472 |
| pcap_wise | Random Forest | 0.9923 | 0.7952 | 0.8631 | 0.7096 |
| pcap_wise | Isolation Forest | 0.5962 | 0.0013 | 0.5335 | 0.0009 |
| pcap_wise | MLP | 0.0016 | 0.1952 | -0.0254 | -0.0211 |

### Table 21: Permutation Importance (ΔROC-AUC)

| Setting | Model | Leading features (ΔROC-AUC) |
| --- | --- | --- |
| unsw_to_cic | XGBoost | flow_packet_count +0.0659 (gain 0.351); flow_bytes +0.0326 (gain 0.079) |
| unsw_to_cic | MLP | flow_ack_ratio +0.0852; flow_interval_var +0.0456; flow_interval_mean +0.0199; flow_size_mean +0.0042 |
| cic_to_unsw | XGBoost | flow_duration +0.2624 (gain 0.012); flow_interval_mean +0.2017 (gain 0.004) |
| cic_to_unsw | MLP | flow_packet_count +0.1810; flow_size_mean +0.0779; flow_bytes +0.0191 |
| time_wise | XGBoost | flow_bytes +0.0540 (gain 0.714); flow_ack_ratio +0.0283 (gain 0.218); flow_duration +0.0064 (gain 0.013); flow_size_mean +0.0006 (gain 0.007) |
| time_wise | MLP | flow_size_mean +0.2680; flow_ack_ratio +0.0991; flow_packet_count +0.0703; flow_duration +0.0278 |

### Table 22: Summary of Main Findings

| Finding | Key evidence | Where |
| --- | --- | --- |
| Transfer is directional | UNSW->CIC MLP F1 0.995 (MCC 0.918); CIC->UNSW all F1 <= 0.0011 | Tables 7-8 |
| Unit mismatch breaks tree models | RF 0.516 -> 0.982; XGB 0.227 -> 0.983 | Tables 10-11 |
| Reverse failure is calibration | Target-optimal MCC up to 0.67 | Table 17 |
| Duplicates inflate scores | 54.8% leakage; 93.7% intra-test copies; MLP -> 0.356 on unique | Tables 12-15 |
| Oracle recoveries are trivial | SVM and IF Prev-Adj: PPR = 1.000, MCC = 0.000 | Table 16 |
| MLP forward relies on off-support | MCC 0.818 -> 0.394 on 5 core features | Table 19 |
| Only XGBoost transfers to ToN-IoT | NF-ToN-IoT-v2 XGB F1 0.700, MCC 0.587 | Table 18 |
