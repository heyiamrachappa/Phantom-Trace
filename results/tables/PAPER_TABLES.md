# PhantomTrace Regenerated Paper Tables (Solely from `results/`)

### Table 1: Split Construction & Structural Isolation

| Strategy | Train N (Prev) | Val N (Prev) | Test N (Prev) | Train/Test Dup % | All-Pos F1 | Isolation Guarantee |
| --- | --- | --- | --- | --- | --- | --- |
| time_wise | 12,000 (0.417) | 3,000 (0.333) | 447,610 (0.355) | 33.57% / 39.38% | 0.5244 | Overnight gap 15.93 h |
| host_wise | 12,000 (0.500) | 2,500 (0.500) | 65,755 (0.726) | 91.95% / 98.22% | 0.8415 | IPs tr/va/te=263/66/110 (overlap=0) |
| unsw_to_cic | 10,000 (0.333) | 2,000 (0.334) | 447,610 (0.355) | 20.89% / 39.38% | 0.5244 | — |
| cic_to_unsw | 10,000 (0.500) | 2,000 (0.500) | 41,961 (0.333) | 48.59% / 24.97% | 0.5000 | — |
| dos_unsw_to_cic | 10,000 (0.333) | 2,000 (0.334) | 90,000 (0.333) | 29.57% / 1.61% | 0.5000 | — |
| dos_cic_to_unsw | 10,000 (0.500) | 2,000 (0.500) | 49,059 (0.333) | 0.20% / 34.53% | 0.5000 | — |

### Table 2: Canonical 11-Feature SI Schema & 5-Core Support

| Canonical SI Feature | 5-Core | CIC-IDS-2017 Mapping | UNSW-NB15 Mapping | NF-ToN-IoT-v2 Mapping |
| --- | --- | --- | --- | --- |
| flow_duration | Yes | Flow Duration (μs → s) | dur (s) | FLOW_DURATION_MILLISECONDS (ms → s) |
| flow_packet_count | Yes | Tot Fwd+Bwd Pkts | spkts + dpkts | IN_PKTS + OUT_PKTS |
| flow_bytes | Yes | TotLen Fwd+Bwd Pkts | sbytes + dbytes | IN_BYTES + OUT_BYTES |
| flow_size_mean | Yes | flow_bytes / flow_packet_count | flow_bytes / flow_packet_count | flow_bytes / flow_packet_count |
| flow_interval_mean | Yes | Flow IAT Mean (μs → s) | 0.5*(sinpkt + dinpkt) (ms → s) | Zero-imputed (absent) |
| flow_size_var | No (11_si) | (Packet Length Std)^2 | Zero-imputed (absent) | Zero-imputed (absent) |
| flow_interval_var | No (11_si) | (Flow IAT Std)^2 (μs^2 → s^2) | Zero-imputed (absent) | Zero-imputed (absent) |
| flow_fin_ratio | No (11_si) | FIN Flag Count / pkts | state == FIN | Zero-imputed (TCP_FLAGS mask) |
| flow_syn_ratio | No (11_si) | SYN Flag Count / pkts | state == SYN | Zero-imputed (TCP_FLAGS mask) |
| flow_rst_ratio | No (11_si) | RST Flag Count / pkts | state == RST | Zero-imputed (TCP_FLAGS mask) |
| flow_ack_ratio | No (11_si) | ACK Flag Count / pkts | Zero-imputed (absent) | Zero-imputed (TCP_FLAGS mask) |

### Table 3: Primary Unit-Corrected 5-Core Common-Support Benchmark

| Strategy | Model | F1 (mean ± SD) | MCC | BA | ROC-AUC | FPR | Alerts/10k | P@1000 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| time_wise | Random Forest | 0.9689 ± 0.0113 | 0.9532 | 0.9712 | 0.9986 | 0.0036 | 3384.3 | 0.9944 |
| time_wise | XGBoost | 0.9829 ± 0.0000 | 0.9737 | 0.9847 | 0.9982 | 0.0041 | 3485.6 | 0.9710 |
| time_wise | LightGBM | 0.9845 ± 0.0000 | 0.9761 | 0.9863 | 0.9981 | 0.0042 | 3498.3 | 0.9700 |
| time_wise | CatBoost | 0.9902 ± 0.0016 | 0.9849 | 0.9918 | 0.9989 | 0.0038 | 3533.1 | 0.9984 |
| time_wise | SVM (RBF+Platt) | 0.9859 ± 0.0000 | 0.9781 | 0.9919 | 0.9977 | 0.0153 | 3648.6 | 0.6710 |
| time_wise | Isolation Forest | 0.9012 ± 0.0908 | 0.8631 | 0.9259 | 0.9943 | 0.0532 | 3559.1 | 0.9908 |
| time_wise | MLP | 0.9825 ± 0.0100 | 0.9730 | 0.9900 | 0.9974 | 0.0191 | 3673.7 | 0.6842 |
| time_wise | All-Positive Reference | 0.5244 | 0.0000 | 0.5000 | 0.5000 | 1.0000 | 10000.0 | 0.3554 |
| host_wise | Random Forest | 0.9161 ± 0.0000 | 0.7609 | 0.9121 | 0.9418 | 0.0308 | 6295.3 | 0.9964 |
| host_wise | XGBoost | 0.9168 ± 0.0000 | 0.7626 | 0.9130 | 0.9426 | 0.0299 | 6299.1 | 1.0000 |
| host_wise | LightGBM | 0.9167 ± 0.0000 | 0.7615 | 0.9122 | 0.9426 | 0.0320 | 6308.4 | 0.9990 |
| host_wise | CatBoost | 0.9166 ± 0.0002 | 0.7622 | 0.9128 | 0.9428 | 0.0298 | 6295.9 | 0.9978 |
| host_wise | SVM (RBF+Platt) | 0.8567 ± 0.0000 | 0.2893 | 0.5722 | 0.3463 | 0.8428 | 9477.3 | 0.9910 |
| host_wise | Isolation Forest | 0.8283 ± 0.0000 | 0.1484 | 0.5500 | 0.3616 | 0.8270 | 8996.8 | 0.1260 |
| host_wise | MLP | 0.8516 ± 0.0071 | 0.3121 | 0.6044 | 0.5138 | 0.7399 | 8916.0 | 0.9940 |
| host_wise | All-Positive Reference | 0.8415 | 0.0000 | 0.5000 | 0.5000 | 1.0000 | 10000.0 | 0.7264 |
| unsw_to_cic | Random Forest | 0.0000 ± 0.0000 | -0.3032 | 0.3891 | 0.1216 | 0.2219 | 1430.4 | 0.0000 |
| unsw_to_cic | XGBoost | 0.0000 ± 0.0000 | -0.2889 | 0.3980 | 0.3369 | 0.2040 | 1314.8 | 0.0000 |
| unsw_to_cic | LightGBM | 0.0000 ± 0.0000 | -0.3261 | 0.3746 | 0.2863 | 0.2509 | 1617.3 | 0.0000 |
| unsw_to_cic | CatBoost | 0.0000 ± 0.0000 | -0.3406 | 0.3651 | 0.2082 | 0.2699 | 1739.8 | 0.0000 |
| unsw_to_cic | SVM (RBF+Platt) | 0.6666 ± 0.0000 | 0.4733 | 0.7243 | 0.9968 | 0.5507 | 7101.6 | 0.3160 |
| unsw_to_cic | Isolation Forest | 0.0000 ± 0.0000 | -0.3831 | 0.3368 | 0.4484 | 0.3264 | 2104.2 | 0.0000 |
| unsw_to_cic | MLP | 0.2579 ± 0.3533 | -0.0779 | 0.4666 | 0.4236 | 0.4666 | 4428.8 | 0.0000 |
| unsw_to_cic | All-Positive Reference | 0.5244 | 0.0000 | 0.5000 | 0.5000 | 1.0000 | 10000.0 | 0.3554 |
| cic_to_unsw | Random Forest | 0.0000 ± 0.0000 | 0.0000 | 0.5000 | 0.5653 | 0.0000 | 0.0 | 0.0216 |
| cic_to_unsw | XGBoost | 0.0001 ± 0.0000 | 0.0024 | 0.5000 | 0.5530 | 0.0000 | 0.5 | 0.5190 |
| cic_to_unsw | LightGBM | 0.0000 ± 0.0000 | 0.0000 | 0.5000 | 0.6086 | 0.0000 | 0.0 | 0.2150 |
| cic_to_unsw | CatBoost | 0.0000 ± 0.0000 | 0.0000 | 0.5000 | 0.5074 | 0.0000 | 0.0 | 0.0036 |
| cic_to_unsw | SVM (RBF+Platt) | 0.0000 ± 0.0000 | 0.0000 | 0.5000 | 0.5551 | 0.0000 | 0.0 | 0.0210 |
| cic_to_unsw | Isolation Forest | 0.0000 ± 0.0000 | 0.0000 | 0.5000 | 0.7530 | 0.0000 | 0.0 | 0.2942 |
| cic_to_unsw | MLP | 0.0001 ± 0.0000 | 0.0024 | 0.5000 | 0.7911 | 0.0000 | 0.5 | 0.0280 |
| cic_to_unsw | All-Positive Reference | 0.5000 | 0.0000 | 0.5000 | 0.5000 | 1.0000 | 10000.0 | 0.3333 |
| unsw_to_ton | Random Forest | 0.0020 ± 0.0011 | -0.1311 | 0.4821 | 0.4329 | 0.0369 | 190.0 | 0.0146 |
| unsw_to_ton | XGBoost | 0.0054 ± 0.0000 | -0.1267 | 0.4818 | 0.2536 | 0.0391 | 209.8 | 0.0840 |
| unsw_to_ton | LightGBM | 0.0027 ± 0.0000 | -0.0998 | 0.4889 | 0.2460 | 0.0235 | 124.5 | 0.0630 |
| unsw_to_ton | CatBoost | 0.0028 ± 0.0002 | -0.1568 | 0.4746 | 0.2365 | 0.0523 | 269.0 | 0.0218 |
| unsw_to_ton | SVM (RBF+Platt) | 0.6757 ± 0.0000 | 0.1615 | 0.5525 | 0.3819 | 0.8271 | 8796.9 | 0.9550 |
| unsw_to_ton | Isolation Forest | 0.0210 ± 0.0032 | -0.1740 | 0.4622 | 0.6317 | 0.0871 | 493.2 | 0.0288 |
| unsw_to_ton | MLP | 0.2688 ± 0.3662 | -0.0479 | 0.4998 | 0.5048 | 0.3734 | 3731.6 | 0.0194 |
| unsw_to_ton | All-Positive Reference | 0.6667 | 0.0000 | 0.5000 | 0.5000 | 1.0000 | 10000.0 | 0.5000 |
| cic_to_ton | Random Forest | 0.0000 ± 0.0000 | 0.0000 | 0.5000 | 0.5775 | 0.0000 | 0.0 | 0.6192 |
| cic_to_ton | XGBoost | 0.0000 ± 0.0000 | -0.0059 | 0.5000 | 0.5339 | 0.0001 | 0.3 | 0.0000 |
| cic_to_ton | LightGBM | 0.0000 ± 0.0000 | 0.0000 | 0.5000 | 0.5410 | 0.0000 | 0.0 | 0.0270 |
| cic_to_ton | CatBoost | 0.0000 ± 0.0000 | 0.0000 | 0.5000 | 0.4919 | 0.0000 | 0.0 | 0.5042 |
| cic_to_ton | SVM (RBF+Platt) | 0.0000 ± 0.0000 | 0.0000 | 0.5000 | 0.3396 | 0.0000 | 0.0 | 0.9740 |
| cic_to_ton | Isolation Forest | 0.0000 ± 0.0000 | 0.0000 | 0.5000 | 0.5559 | 0.0000 | 0.0 | 0.4768 |
| cic_to_ton | MLP | 0.0000 ± 0.0000 | -0.0066 | 0.5000 | 0.3744 | 0.0001 | 0.5 | 0.9560 |
| cic_to_ton | All-Positive Reference | 0.6667 | 0.0000 | 0.5000 | 0.5000 | 1.0000 | 10000.0 | 0.5000 |

### Table 4: Schema Sensitivity — 5-Core vs 11-SI Features

| Strategy | Model | 5-Core F1 | 11-SI F1 | 5-Core MCC | 11-SI MCC | ΔMCC (11−5) | 5-Core ROC | 11-SI ROC |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| time_wise | Random Forest | 0.9689 | 0.9913 | 0.9532 | 0.9865 | +0.0333 | 0.9986 | 0.9988 |
| time_wise | XGBoost | 0.9829 | 0.9822 | 0.9737 | 0.9728 | -0.0009 | 0.9982 | 0.9988 |
| time_wise | LightGBM | 0.9845 | 0.9913 | 0.9761 | 0.9865 | +0.0104 | 0.9981 | 0.9987 |
| time_wise | CatBoost | 0.9902 | 0.9934 | 0.9849 | 0.9898 | +0.0049 | 0.9989 | 0.9984 |
| time_wise | SVM (RBF+Platt) | 0.9859 | 0.9939 | 0.9781 | 0.9905 | +0.0124 | 0.9977 | 0.9974 |
| time_wise | Isolation Forest | 0.9012 | 0.6068 | 0.8631 | 0.3382 | -0.5249 | 0.9943 | 0.3892 |
| time_wise | MLP | 0.9825 | 0.9932 | 0.9730 | 0.9895 | +0.0165 | 0.9974 | 0.9969 |
| host_wise | Random Forest | 0.9161 | 0.9160 | 0.7609 | 0.7607 | -0.0002 | 0.9418 | 0.9420 |
| host_wise | XGBoost | 0.9168 | 0.9168 | 0.7626 | 0.7626 | +0.0000 | 0.9426 | 0.9426 |
| host_wise | LightGBM | 0.9167 | 0.9167 | 0.7615 | 0.7615 | +0.0000 | 0.9426 | 0.9426 |
| host_wise | CatBoost | 0.9166 | 0.9166 | 0.7622 | 0.7622 | +0.0000 | 0.9428 | 0.9428 |
| host_wise | SVM (RBF+Platt) | 0.8567 | 0.8567 | 0.2893 | 0.2893 | +0.0000 | 0.3463 | 0.3463 |
| host_wise | Isolation Forest | 0.8283 | 0.8283 | 0.1484 | 0.1482 | -0.0002 | 0.3616 | 0.3618 |
| host_wise | MLP | 0.8516 | 0.8543 | 0.3121 | 0.3021 | -0.0100 | 0.5138 | 0.4069 |
| unsw_to_cic | Random Forest | 0.0000 | 0.0000 | -0.3032 | -0.2989 | +0.0043 | 0.1216 | 0.1414 |
| unsw_to_cic | XGBoost | 0.0000 | 0.0000 | -0.2889 | -0.2889 | +0.0000 | 0.3369 | 0.3369 |
| unsw_to_cic | LightGBM | 0.0000 | 0.0000 | -0.3261 | -0.3261 | +0.0000 | 0.2863 | 0.2863 |
| unsw_to_cic | CatBoost | 0.0000 | 0.0000 | -0.3406 | -0.3256 | +0.0150 | 0.2082 | 0.1903 |
| unsw_to_cic | SVM (RBF+Platt) | 0.6666 | 0.0002 | 0.4733 | -0.1085 | -0.5818 | 0.9968 | 0.4731 |
| unsw_to_cic | Isolation Forest | 0.0000 | 0.0000 | -0.3831 | -0.3599 | +0.0232 | 0.4484 | 0.4109 |
| unsw_to_cic | MLP | 0.2579 | 0.0004 | -0.0779 | -0.2646 | -0.1867 | 0.4236 | 0.5162 |
| cic_to_unsw | Random Forest | 0.0000 | 0.0000 | 0.0000 | 0.0000 | +0.0000 | 0.5653 | 0.4446 |
| cic_to_unsw | XGBoost | 0.0001 | 0.0000 | 0.0024 | 0.0000 | -0.0024 | 0.5530 | 0.5112 |
| cic_to_unsw | LightGBM | 0.0000 | 0.0000 | 0.0000 | 0.0000 | +0.0000 | 0.6086 | 0.4244 |
| cic_to_unsw | CatBoost | 0.0000 | 0.0000 | 0.0000 | 0.0000 | +0.0000 | 0.5074 | 0.7289 |
| cic_to_unsw | SVM (RBF+Platt) | 0.0000 | 0.0000 | 0.0000 | 0.0000 | +0.0000 | 0.5551 | 0.7004 |
| cic_to_unsw | Isolation Forest | 0.0000 | 0.6676 | 0.0000 | 0.4899 | +0.4899 | 0.7530 | 0.7618 |
| cic_to_unsw | MLP | 0.0001 | 0.0003 | 0.0024 | -0.0111 | -0.0135 | 0.7911 | 0.7892 |
| unsw_to_ton | Random Forest | 0.0020 | 0.0017 | -0.1311 | -0.1290 | +0.0021 | 0.4329 | 0.3502 |
| unsw_to_ton | XGBoost | 0.0054 | 0.0054 | -0.1267 | -0.1267 | +0.0000 | 0.2536 | 0.2536 |
| unsw_to_ton | LightGBM | 0.0027 | 0.0027 | -0.0998 | -0.0998 | +0.0000 | 0.2460 | 0.2460 |
| unsw_to_ton | CatBoost | 0.0028 | 0.0029 | -0.1568 | -0.1590 | -0.0022 | 0.2365 | 0.2413 |
| unsw_to_ton | SVM (RBF+Platt) | 0.6757 | 0.6757 | 0.1615 | 0.1617 | +0.0002 | 0.3819 | 0.3819 |
| unsw_to_ton | Isolation Forest | 0.0210 | 0.1492 | -0.1740 | -0.0706 | +0.1034 | 0.6317 | 0.6364 |
| unsw_to_ton | MLP | 0.2688 | 0.4053 | -0.0479 | 0.0260 | +0.0739 | 0.5048 | 0.4655 |
| cic_to_ton | Random Forest | 0.0000 | 0.0000 | 0.0000 | 0.0000 | +0.0000 | 0.5775 | 0.5073 |
| cic_to_ton | XGBoost | 0.0000 | 0.0000 | -0.0059 | 0.0000 | +0.0059 | 0.5339 | 0.4768 |
| cic_to_ton | LightGBM | 0.0000 | 0.0000 | 0.0000 | 0.0000 | +0.0000 | 0.5410 | 0.4863 |
| cic_to_ton | CatBoost | 0.0000 | 0.0000 | 0.0000 | 0.0000 | +0.0000 | 0.4919 | 0.5406 |
| cic_to_ton | SVM (RBF+Platt) | 0.0000 | 0.0000 | 0.0000 | 0.0000 | +0.0000 | 0.3396 | 0.3586 |
| cic_to_ton | Isolation Forest | 0.0000 | 0.6616 | 0.0000 | 0.0712 | +0.0712 | 0.5559 | 0.6795 |
| cic_to_ton | MLP | 0.0000 | 0.0000 | -0.0066 | 0.0000 | +0.0066 | 0.3744 | 0.3648 |

### Table 5: Operational Low-Prevalence Evaluation (1%, 5%, 10%)

| Strategy | Prevalence | Model | F1 | MCC | BA | FPR | Alerts/10k | P@1000 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| unsw_to_cic | 1.00% | Random Forest | 0.0000 | -0.0533 | 0.3891 | 0.2219 | 2196.7 | 0.0000 |
| unsw_to_cic | 1.00% | XGBoost | 0.0000 | -0.0506 | 0.3980 | 0.2040 | 2019.3 | 0.0000 |
| unsw_to_cic | 1.00% | LightGBM | 0.0000 | -0.0578 | 0.3746 | 0.2509 | 2483.8 | 0.0000 |
| unsw_to_cic | 1.00% | CatBoost | 0.0000 | -0.0607 | 0.3651 | 0.2699 | 2671.9 | 0.0000 |
| unsw_to_cic | 1.00% | SVM (RBF+Platt) | 0.0354 | 0.0899 | 0.7245 | 0.5507 | 5552.3 | 0.2820 |
| unsw_to_cic | 1.00% | Isolation Forest | 0.0000 | -0.0696 | 0.3368 | 0.3264 | 3231.6 | 0.0000 |
| unsw_to_cic | 1.00% | MLP | 0.0129 | -0.0140 | 0.4666 | 0.4666 | 4659.5 | 0.0000 |
| unsw_to_cic | 5.00% | Random Forest | 0.0000 | -0.1185 | 0.3891 | 0.2219 | 2107.9 | 0.0000 |
| unsw_to_cic | 5.00% | XGBoost | 0.0000 | -0.1125 | 0.3980 | 0.2040 | 1937.7 | 0.0000 |
| unsw_to_cic | 5.00% | LightGBM | 0.0000 | -0.1283 | 0.3746 | 0.2509 | 2383.5 | 0.0000 |
| unsw_to_cic | 5.00% | CatBoost | 0.0000 | -0.1347 | 0.3651 | 0.2699 | 2564.0 | 0.0000 |
| unsw_to_cic | 5.00% | SVM (RBF+Platt) | 0.1603 | 0.1976 | 0.7242 | 0.5507 | 5731.6 | 0.3030 |
| unsw_to_cic | 5.00% | Isolation Forest | 0.0000 | -0.1540 | 0.3368 | 0.3264 | 3101.0 | 0.0000 |
| unsw_to_cic | 5.00% | MLP | 0.0592 | -0.0312 | 0.4666 | 0.4666 | 4632.7 | 0.0000 |
| unsw_to_cic | 10.00% | Random Forest | 0.0000 | -0.1665 | 0.3891 | 0.2219 | 1997.0 | 0.0000 |
| unsw_to_cic | 10.00% | XGBoost | 0.0000 | -0.1581 | 0.3980 | 0.2040 | 1835.7 | 0.0000 |
| unsw_to_cic | 10.00% | LightGBM | 0.0000 | -0.1800 | 0.3746 | 0.2509 | 2258.1 | 0.0000 |
| unsw_to_cic | 10.00% | CatBoost | 0.0000 | -0.1888 | 0.3651 | 0.2699 | 2429.0 | 0.0000 |
| unsw_to_cic | 10.00% | SVM (RBF+Platt) | 0.2873 | 0.2742 | 0.7243 | 0.5507 | 5956.0 | 0.3060 |
| unsw_to_cic | 10.00% | Isolation Forest | 0.0000 | -0.2152 | 0.3368 | 0.3264 | 2937.8 | 0.0000 |
| unsw_to_cic | 10.00% | MLP | 0.1073 | -0.0435 | 0.4666 | 0.4666 | 4599.4 | 0.0000 |
| time_wise | 1.00% | Random Forest | 0.8251 | 0.8305 | 0.9731 | 0.0036 | 130.2 | 0.8420 |
| time_wise | 1.00% | XGBoost | 0.8194 | 0.8278 | 0.9843 | 0.0041 | 137.4 | 0.6100 |
| time_wise | 1.00% | LightGBM | 0.8178 | 0.8270 | 0.9868 | 0.0042 | 139.1 | 0.6530 |
| time_wise | 1.00% | CatBoost | 0.8367 | 0.8451 | 0.9922 | 0.0038 | 136.3 | 0.9536 |
| time_wise | 1.00% | SVM (RBF+Platt) | 0.5695 | 0.6260 | 0.9922 | 0.0153 | 251.1 | 0.4110 |
| time_wise | 1.00% | Isolation Forest | 0.5478 | 0.5931 | 0.9260 | 0.0532 | 617.0 | 0.8712 |
| time_wise | 1.00% | MLP | 0.5416 | 0.6039 | 0.9902 | 0.0191 | 289.4 | 0.4130 |
| time_wise | 5.00% | Random Forest | 0.9395 | 0.9364 | 0.9713 | 0.0036 | 506.9 | 0.9640 |
| time_wise | 5.00% | XGBoost | 0.9488 | 0.9464 | 0.9841 | 0.0041 | 524.6 | 0.7470 |
| time_wise | 5.00% | LightGBM | 0.9494 | 0.9470 | 0.9856 | 0.0042 | 527.4 | 0.7370 |
| time_wise | 5.00% | CatBoost | 0.9585 | 0.9567 | 0.9913 | 0.0038 | 529.1 | 0.9912 |
| time_wise | 5.00% | SVM (RBF+Platt) | 0.8727 | 0.8729 | 0.9917 | 0.0153 | 644.4 | 0.4430 |
| time_wise | 5.00% | Isolation Forest | 0.7226 | 0.7411 | 0.9258 | 0.0532 | 957.6 | 0.9596 |
| time_wise | 5.00% | MLP | 0.8508 | 0.8535 | 0.9898 | 0.0191 | 681.2 | 0.4422 |
| time_wise | 10.00% | Random Forest | 0.9567 | 0.9521 | 0.9715 | 0.0036 | 978.6 | 0.9826 |
| time_wise | 10.00% | XGBoost | 0.9684 | 0.9648 | 0.9844 | 0.0041 | 1009.4 | 0.8760 |
| time_wise | 10.00% | LightGBM | 0.9695 | 0.9661 | 0.9860 | 0.0042 | 1013.8 | 0.8540 |
| time_wise | 10.00% | CatBoost | 0.9767 | 0.9741 | 0.9915 | 0.0038 | 1020.8 | 0.9940 |
| time_wise | 10.00% | SVM (RBF+Platt) | 0.9351 | 0.9298 | 0.9918 | 0.0153 | 1136.2 | 0.4740 |
| time_wise | 10.00% | Isolation Forest | 0.7977 | 0.7962 | 0.9258 | 0.0532 | 1383.3 | 0.9630 |
| time_wise | 10.00% | MLP | 0.9217 | 0.9162 | 0.9899 | 0.0191 | 1171.1 | 0.4774 |
| host_wise | 1.00% | Random Forest | 0.3556 | 0.4324 | 0.9214 | 0.0308 | 392.1 | 0.1590 |
| host_wise | 1.00% | XGBoost | 0.3636 | 0.4400 | 0.9246 | 0.0299 | 384.1 | 0.1610 |
| host_wise | 1.00% | LightGBM | 0.3486 | 0.4279 | 0.9236 | 0.0320 | 405.0 | 0.1610 |
| host_wise | 1.00% | CatBoost | 0.3648 | 0.4409 | 0.9247 | 0.0298 | 383.1 | 0.1610 |
| host_wise | 1.00% | SVM (RBF+Platt) | 0.0232 | 0.0402 | 0.5731 | 0.8428 | 8442.6 | 0.0260 |
| host_wise | 1.00% | Isolation Forest | 0.0219 | 0.0239 | 0.5453 | 0.8270 | 8279.3 | 0.0050 |
| host_wise | 1.00% | MLP | 0.0264 | 0.0519 | 0.6125 | 0.7399 | 7421.3 | 0.0620 |
| host_wise | 5.00% | Random Forest | 0.7025 | 0.6969 | 0.9136 | 0.0308 | 721.3 | 0.7878 |
| host_wise | 5.00% | XGBoost | 0.7070 | 0.7010 | 0.9138 | 0.0299 | 712.9 | 0.7860 |
| host_wise | 5.00% | LightGBM | 0.6961 | 0.6910 | 0.9132 | 0.0320 | 733.5 | 0.7880 |
| host_wise | 5.00% | CatBoost | 0.7065 | 0.7003 | 0.9128 | 0.0298 | 710.9 | 0.7856 |
| host_wise | 5.00% | SVM (RBF+Platt) | 0.1097 | 0.0882 | 0.5723 | 0.8428 | 8500.2 | 0.1250 |
| host_wise | 5.00% | Isolation Forest | 0.1058 | 0.0621 | 0.5532 | 0.8270 | 8323.5 | 0.0110 |
| host_wise | 5.00% | MLP | 0.1207 | 0.1076 | 0.6047 | 0.7399 | 7503.5 | 0.2794 |
| host_wise | 10.00% | Random Forest | 0.8039 | 0.7825 | 0.9137 | 0.0308 | 1135.1 | 0.9278 |
| host_wise | 10.00% | XGBoost | 0.8075 | 0.7865 | 0.9148 | 0.0299 | 1128.7 | 0.9410 |
| host_wise | 10.00% | LightGBM | 0.8004 | 0.7788 | 0.9137 | 0.0320 | 1147.7 | 0.9420 |
| host_wise | 10.00% | CatBoost | 0.8063 | 0.7851 | 0.9134 | 0.0298 | 1125.0 | 0.9420 |
| host_wise | 10.00% | SVM (RBF+Platt) | 0.2061 | 0.1232 | 0.5719 | 0.8428 | 8571.6 | 0.2600 |
| host_wise | 10.00% | Isolation Forest | 0.1983 | 0.0828 | 0.5510 | 0.8270 | 8372.2 | 0.0180 |
| host_wise | 10.00% | MLP | 0.2231 | 0.1488 | 0.6038 | 0.7399 | 7606.4 | 0.4948 |

### Table 6: Unit-Mismatch Ablation & Raw vs Engelen-Cleaned CIC-IDS-2017

| Experiment | Condition | Model | F1 | MCC | ROC-AUC | FPR |
| --- | --- | --- | --- | --- | --- | --- |
| Unit Ablation | UNSW→CIC (11_si) | Random Forest | 0.0000 | -0.2989 | 0.1414 | 0.2164 |
| Unit Ablation | UNSW→CIC (11_si) | XGBoost | 0.0000 | -0.2889 | 0.3369 | 0.2040 |
| Unit Ablation | UNSW→CIC (11_si) | LightGBM | 0.0000 | -0.3261 | 0.2863 | 0.2509 |
| Unit Ablation | UNSW→CIC (11_si) | CatBoost | 0.0000 | -0.3256 | 0.1903 | 0.2504 |
| Unit Ablation | UNSW→CIC (11_si) | SVM (RBF+Platt) | 0.0002 | -0.1085 | 0.4731 | 0.0328 |
| Unit Ablation | UNSW→CIC (11_si) | Isolation Forest | 0.0000 | -0.3599 | 0.4109 | 0.2977 |
| Unit Ablation | UNSW→CIC (11_si) | MLP | 0.0004 | -0.2646 | 0.5162 | 0.1981 |
| Unit Ablation | UNSW→CIC (Uncorrected μs) | Random Forest | 0.0000 | -0.1919 | 0.0901 | 0.0984 |
| Unit Ablation | UNSW→CIC (Uncorrected μs) | XGBoost | 0.0000 | -0.1595 | 0.5746 | 0.0684 |
| Unit Ablation | UNSW→CIC (Uncorrected μs) | LightGBM | 0.0000 | -0.1781 | 0.4217 | 0.0844 |
| Unit Ablation | UNSW→CIC (Uncorrected μs) | CatBoost | 0.0000 | -0.2061 | 0.2238 | 0.1117 |
| Unit Ablation | UNSW→CIC (Uncorrected μs) | SVM (RBF+Platt) | 0.0002 | -0.0315 | 0.5029 | 0.0031 |
| Unit Ablation | UNSW→CIC (Uncorrected μs) | Isolation Forest | 0.0000 | -0.1029 | 0.7632 | 0.0435 |
| Unit Ablation | UNSW→CIC (Uncorrected μs) | MLP | 0.0002 | -0.0819 | 0.7566 | 0.0263 |
| Unit Ablation | CIC→UNSW (11_si) | Random Forest | 0.0000 | 0.0000 | 0.4446 | 0.0000 |
| Unit Ablation | CIC→UNSW (11_si) | XGBoost | 0.0000 | 0.0000 | 0.5112 | 0.0000 |
| Unit Ablation | CIC→UNSW (11_si) | LightGBM | 0.0000 | 0.0000 | 0.4244 | 0.0000 |
| Unit Ablation | CIC→UNSW (11_si) | CatBoost | 0.0000 | 0.0000 | 0.7289 | 0.0000 |
| Unit Ablation | CIC→UNSW (11_si) | SVM (RBF+Platt) | 0.0000 | 0.0000 | 0.7004 | 0.0000 |
| Unit Ablation | CIC→UNSW (11_si) | Isolation Forest | 0.6676 | 0.4899 | 0.7618 | 0.4618 |
| Unit Ablation | CIC→UNSW (11_si) | MLP | 0.0003 | -0.0111 | 0.7892 | 0.0007 |
| Unit Ablation | CIC→UNSW (Uncorrected μs) | Random Forest | 0.0000 | 0.0000 | 0.4823 | 0.0000 |
| Unit Ablation | CIC→UNSW (Uncorrected μs) | XGBoost | 0.0000 | 0.0000 | 0.5054 | 0.0000 |
| Unit Ablation | CIC→UNSW (Uncorrected μs) | LightGBM | 0.0000 | 0.0000 | 0.4477 | 0.0000 |
| Unit Ablation | CIC→UNSW (Uncorrected μs) | CatBoost | 0.0000 | 0.0000 | 0.4962 | 0.0000 |
| Unit Ablation | CIC→UNSW (Uncorrected μs) | SVM (RBF+Platt) | 0.0000 | 0.0000 | 0.6995 | 0.0000 |
| Unit Ablation | CIC→UNSW (Uncorrected μs) | Isolation Forest | 0.6495 | 0.4626 | 0.7453 | 0.5209 |
| Unit Ablation | CIC→UNSW (Uncorrected μs) | MLP | 0.0003 | -0.0113 | 0.7538 | 0.0007 |
| Raw vs Cleaned CIC | Raw CIC (dup=63.43%) | Random Forest | 0.0000 | -0.3167 | 0.1578 | 0.1675 |
| Raw vs Cleaned CIC | Raw CIC (dup=63.43%) | XGBoost | 0.0000 | -0.2767 | 0.3831 | 0.1300 |
| Raw vs Cleaned CIC | Raw CIC (dup=63.43%) | LightGBM | 0.0000 | -0.3179 | 0.3675 | 0.1685 |
| Raw vs Cleaned CIC | Raw CIC (dup=63.43%) | CatBoost | 0.0000 | -0.3484 | 0.2459 | 0.1996 |
| Raw vs Cleaned CIC | Raw CIC (dup=63.43%) | SVM (RBF+Platt) | 0.7792 | 0.4318 | 0.9257 | 0.7018 |
| Raw vs Cleaned CIC | Raw CIC (dup=63.43%) | Isolation Forest | 0.0000 | -0.3732 | 0.4846 | 0.2267 |
| Raw vs Cleaned CIC | Raw CIC (dup=63.43%) | MLP | 0.3064 | -0.0784 | 0.4219 | 0.4471 |
| Raw vs Cleaned CIC | Cleaned CIC (dup=39.38%) | Random Forest | 0.0000 | -0.3032 | 0.1216 | 0.2219 |
| Raw vs Cleaned CIC | Cleaned CIC (dup=39.38%) | XGBoost | 0.0000 | -0.2889 | 0.3369 | 0.2040 |
| Raw vs Cleaned CIC | Cleaned CIC (dup=39.38%) | LightGBM | 0.0000 | -0.3261 | 0.2863 | 0.2509 |
| Raw vs Cleaned CIC | Cleaned CIC (dup=39.38%) | CatBoost | 0.0000 | -0.3406 | 0.2082 | 0.2699 |
| Raw vs Cleaned CIC | Cleaned CIC (dup=39.38%) | SVM (RBF+Platt) | 0.6666 | 0.4733 | 0.9968 | 0.5507 |
| Raw vs Cleaned CIC | Cleaned CIC (dup=39.38%) | Isolation Forest | 0.0000 | -0.3831 | 0.4484 | 0.3264 |
| Raw vs Cleaned CIC | Cleaned CIC (dup=39.38%) | MLP | 0.2579 | -0.0779 | 0.4236 | 0.4666 |

### Table 7: Unit-Corrected Duplicate Capping & Controlled-Prevalence Ablation

| Cohort | N | Prevalence | Model | F1 | MCC | ROC-AUC | FPR |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Dup cap_1 | 241008 | 0.0047 | Random Forest | 0.0000 | -0.0373 | 0.2232 | 0.2309 |
| Dup cap_1 | 241008 | 0.0047 | XGBoost | 0.0000 | -0.0362 | 0.2698 | 0.2188 |
| Dup cap_1 | 241008 | 0.0047 | LightGBM | 0.0000 | -0.0397 | 0.2688 | 0.2517 |
| Dup cap_1 | 241008 | 0.0047 | CatBoost | 0.0000 | -0.0445 | 0.1924 | 0.2977 |
| Dup cap_1 | 241008 | 0.0047 | SVM (RBF+Platt) | 0.0173 | 0.0578 | 0.9118 | 0.4844 |
| Dup cap_1 | 241008 | 0.0047 | Isolation Forest | 0.0000 | -0.0403 | 0.4968 | 0.2575 |
| Dup cap_1 | 241008 | 0.0047 | MLP | 0.0062 | -0.0136 | 0.4011 | 0.4737 |
| Dup cap_2 | 255167 | 0.0060 | Random Forest | 0.0000 | -0.0420 | 0.2141 | 0.2290 |
| Dup cap_2 | 255167 | 0.0060 | XGBoost | 0.0000 | -0.0406 | 0.2846 | 0.2161 |
| Dup cap_2 | 255167 | 0.0060 | LightGBM | 0.0000 | -0.0451 | 0.2721 | 0.2537 |
| Dup cap_2 | 255167 | 0.0060 | CatBoost | 0.0000 | -0.0496 | 0.1977 | 0.2913 |
| Dup cap_2 | 255167 | 0.0060 | SVM (RBF+Platt) | 0.0219 | 0.0663 | 0.9329 | 0.5014 |
| Dup cap_2 | 255167 | 0.0060 | Isolation Forest | 0.0000 | -0.0484 | 0.4808 | 0.2815 |
| Dup cap_2 | 255167 | 0.0060 | MLP | 0.0079 | -0.0142 | 0.4062 | 0.4719 |
| Dup cap_5 | 271380 | 0.0078 | Random Forest | 0.0000 | -0.0476 | 0.1962 | 0.2263 |
| Dup cap_5 | 271380 | 0.0078 | XGBoost | 0.0000 | -0.0455 | 0.3033 | 0.2107 |
| Dup cap_5 | 271380 | 0.0078 | LightGBM | 0.0000 | -0.0514 | 0.2754 | 0.2535 |
| Dup cap_5 | 271380 | 0.0078 | CatBoost | 0.0000 | -0.0552 | 0.2044 | 0.2819 |
| Dup cap_5 | 271380 | 0.0078 | SVM (RBF+Platt) | 0.0278 | 0.0754 | 0.9502 | 0.5221 |
| Dup cap_5 | 271380 | 0.0078 | Isolation Forest | 0.0000 | -0.0587 | 0.4603 | 0.3067 |
| Dup cap_5 | 271380 | 0.0078 | MLP | 0.0102 | -0.0150 | 0.4103 | 0.4695 |
| Dup cap_10 | 281835 | 0.0101 | Random Forest | 0.0000 | -0.0540 | 0.1810 | 0.2247 |
| Dup cap_10 | 281835 | 0.0101 | XGBoost | 0.0000 | -0.0513 | 0.3172 | 0.2064 |
| Dup cap_10 | 281835 | 0.0101 | LightGBM | 0.0000 | -0.0583 | 0.2773 | 0.2521 |
| Dup cap_10 | 281835 | 0.0101 | CatBoost | 0.0000 | -0.0620 | 0.2077 | 0.2761 |
| Dup cap_10 | 281835 | 0.0101 | SVM (RBF+Platt) | 0.0354 | 0.0858 | 0.9622 | 0.5362 |
| Dup cap_10 | 281835 | 0.0101 | Isolation Forest | 0.0000 | -0.0687 | 0.4490 | 0.3183 |
| Dup cap_10 | 281835 | 0.0101 | MLP | 0.0130 | -0.0162 | 0.4133 | 0.4679 |
| Dup uncapped | 447610 | 0.3554 | Random Forest | 0.0000 | -0.3032 | 0.1216 | 0.2219 |
| Dup uncapped | 447610 | 0.3554 | XGBoost | 0.0000 | -0.2889 | 0.3369 | 0.2040 |
| Dup uncapped | 447610 | 0.3554 | LightGBM | 0.0000 | -0.3261 | 0.2863 | 0.2509 |
| Dup uncapped | 447610 | 0.3554 | CatBoost | 0.0000 | -0.3406 | 0.2082 | 0.2699 |
| Dup uncapped | 447610 | 0.3554 | SVM (RBF+Platt) | 0.6666 | 0.4733 | 0.9968 | 0.5507 |
| Dup uncapped | 447610 | 0.3554 | Isolation Forest | 0.0000 | -0.3831 | 0.4484 | 0.3264 |
| Dup uncapped | 447610 | 0.3554 | MLP | 0.2579 | -0.0779 | 0.4236 | 0.4666 |
| Ctrl full_nat | 447610 | 0.3554 | Random Forest | 0.0000 | -0.3032 | 0.1216 | 0.2219 |
| Ctrl full_nat | 447610 | 0.3554 | XGBoost | 0.0000 | -0.2889 | 0.3369 | 0.2040 |
| Ctrl full_nat | 447610 | 0.3554 | LightGBM | 0.0000 | -0.3261 | 0.2863 | 0.2509 |
| Ctrl full_nat | 447610 | 0.3554 | CatBoost | 0.0000 | -0.3406 | 0.2082 | 0.2699 |
| Ctrl full_nat | 447610 | 0.3554 | SVM (RBF+Platt) | 0.6666 | 0.4733 | 0.9968 | 0.5507 |
| Ctrl full_nat | 447610 | 0.3554 | Isolation Forest | 0.0000 | -0.3831 | 0.4484 | 0.3264 |
| Ctrl full_nat | 447610 | 0.3554 | MLP | 0.2579 | -0.0779 | 0.4236 | 0.4666 |
| Ctrl unique_at_full_prev | 3180 | 0.3553 | Random Forest | 0.0013 | -0.3011 | 0.2219 | 0.2211 |
| Ctrl unique_at_full_prev | 3180 | 0.3553 | XGBoost | 0.0000 | -0.2844 | 0.2697 | 0.1985 |
| Ctrl unique_at_full_prev | 3180 | 0.3553 | LightGBM | 0.0000 | -0.3157 | 0.2646 | 0.2376 |
| Ctrl unique_at_full_prev | 3180 | 0.3553 | CatBoost | 0.0000 | -0.3496 | 0.1914 | 0.2818 |
| Ctrl unique_at_full_prev | 3180 | 0.3553 | SVM (RBF+Platt) | 0.6518 | 0.4213 | 0.9108 | 0.4829 |
| Ctrl unique_at_full_prev | 3180 | 0.3553 | Isolation Forest | 0.0003 | -0.3256 | 0.5064 | 0.2513 |
| Ctrl unique_at_full_prev | 3180 | 0.3553 | MLP | 0.2561 | -0.1175 | 0.3926 | 0.4821 |
| Ctrl unique_nat | 241008 | 0.0047 | Random Forest | 0.0000 | -0.0373 | 0.2232 | 0.2309 |
| Ctrl unique_nat | 241008 | 0.0047 | XGBoost | 0.0000 | -0.0362 | 0.2698 | 0.2188 |
| Ctrl unique_nat | 241008 | 0.0047 | LightGBM | 0.0000 | -0.0397 | 0.2688 | 0.2517 |
| Ctrl unique_nat | 241008 | 0.0047 | CatBoost | 0.0000 | -0.0445 | 0.1924 | 0.2977 |
| Ctrl unique_nat | 241008 | 0.0047 | SVM (RBF+Platt) | 0.0173 | 0.0578 | 0.9118 | 0.4844 |
| Ctrl unique_nat | 241008 | 0.0047 | Isolation Forest | 0.0000 | -0.0403 | 0.4968 | 0.2575 |
| Ctrl unique_nat | 241008 | 0.0047 | MLP | 0.0062 | -0.0136 | 0.4011 | 0.4737 |
| Ctrl full_at_unique_prev | 289903 | 0.0047 | Random Forest | 0.0000 | -0.0365 | 0.1203 | 0.2219 |
| Ctrl full_at_unique_prev | 289903 | 0.0047 | XGBoost | 0.0000 | -0.0346 | 0.3362 | 0.2040 |
| Ctrl full_at_unique_prev | 289903 | 0.0047 | LightGBM | 0.0000 | -0.0396 | 0.2864 | 0.2509 |
| Ctrl full_at_unique_prev | 289903 | 0.0047 | CatBoost | 0.0000 | -0.0416 | 0.2080 | 0.2699 |
| Ctrl full_at_unique_prev | 289903 | 0.0047 | SVM (RBF+Platt) | 0.0168 | 0.0617 | 0.9974 | 0.5507 |
| Ctrl full_at_unique_prev | 289903 | 0.0047 | Isolation Forest | 0.0000 | -0.0477 | 0.4483 | 0.3264 |
| Ctrl full_at_unique_prev | 289903 | 0.0047 | MLP | 0.0061 | -0.0096 | 0.4237 | 0.4666 |

### Table 8: Unified Source Calibration & Oracle Bounds

| Direction | Schema | Model | Method | F1 | MCC | BA | FPR | Threshold |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| unsw_to_cic | 5_core | Random Forest | Uncalibrated (τ=0.5) | 0.0000 | -0.3032 | 0.3891 | 0.2219 | 0.5000 |
| unsw_to_cic | 5_core | Random Forest | Platt (τ=0.5) | 0.0000 | -0.2870 | 0.3991 | 0.2018 | 0.5000 |
| unsw_to_cic | 5_core | Random Forest | Isotonic (τ=0.5) | 0.0000 | -0.4021 | 0.3239 | 0.3522 | 0.5000 |
| unsw_to_cic | 5_core | Random Forest | Source-Optimal F1 | 0.0000 | -0.4015 | 0.3243 | 0.3513 | 0.3840 |
| unsw_to_cic | 5_core | Random Forest | Prevalence-Adjusted (Oracle) | 0.0000 | -0.3211 | 0.3778 | 0.2445 | 0.5000 |
| unsw_to_cic | 5_core | Random Forest | Target-Optimal MCC (Oracle) | 0.5402 | 0.1461 | 0.5313 | 0.9348 | 0.0154 |
| unsw_to_cic | 5_core | XGBoost | Uncalibrated (τ=0.5) | 0.0000 | -0.2889 | 0.3980 | 0.2040 | 0.5000 |
| unsw_to_cic | 5_core | XGBoost | Platt (τ=0.5) | 0.0000 | -0.2880 | 0.3986 | 0.2029 | 0.5000 |
| unsw_to_cic | 5_core | XGBoost | Isotonic (τ=0.5) | 0.0000 | -0.3050 | 0.3880 | 0.2240 | 0.5000 |
| unsw_to_cic | 5_core | XGBoost | Source-Optimal F1 | 0.0000 | -0.3029 | 0.3893 | 0.2213 | 0.4489 |
| unsw_to_cic | 5_core | XGBoost | Prevalence-Adjusted (Oracle) | 0.0000 | -0.2957 | 0.3938 | 0.2124 | 0.5000 |
| unsw_to_cic | 5_core | XGBoost | Target-Optimal MCC (Oracle) | 0.6195 | 0.3802 | 0.6615 | 0.6763 | 0.0279 |
| unsw_to_cic | 5_core | LightGBM | Uncalibrated (τ=0.5) | 0.0000 | -0.3261 | 0.3746 | 0.2509 | 0.5000 |
| unsw_to_cic | 5_core | LightGBM | Platt (τ=0.5) | 0.0000 | -0.3146 | 0.3819 | 0.2362 | 0.5000 |
| unsw_to_cic | 5_core | LightGBM | Isotonic (τ=0.5) | 0.0000 | -0.2404 | 0.4264 | 0.1472 | 0.5000 |
| unsw_to_cic | 5_core | LightGBM | Source-Optimal F1 | 0.0000 | -0.1956 | 0.4496 | 0.1007 | 0.7287 |
| unsw_to_cic | 5_core | LightGBM | Prevalence-Adjusted (Oracle) | 0.0000 | -0.3419 | 0.3643 | 0.2714 | 0.5000 |
| unsw_to_cic | 5_core | LightGBM | Target-Optimal MCC (Oracle) | 0.6019 | 0.3392 | 0.6360 | 0.7236 | 0.0320 |
| unsw_to_cic | 5_core | CatBoost | Uncalibrated (τ=0.5) | 0.0000 | -0.3406 | 0.3651 | 0.2699 | 0.5000 |
| unsw_to_cic | 5_core | CatBoost | Platt (τ=0.5) | 0.0000 | -0.3200 | 0.3784 | 0.2432 | 0.5000 |
| unsw_to_cic | 5_core | CatBoost | Isotonic (τ=0.5) | 0.0000 | -0.3087 | 0.3850 | 0.2301 | 0.5000 |
| unsw_to_cic | 5_core | CatBoost | Source-Optimal F1 | 0.0000 | -0.3045 | 0.3875 | 0.2250 | 0.5981 |
| unsw_to_cic | 5_core | CatBoost | Prevalence-Adjusted (Oracle) | 0.0000 | -0.3487 | 0.3597 | 0.2806 | 0.5000 |
| unsw_to_cic | 5_core | CatBoost | Target-Optimal MCC (Oracle) | 0.5779 | 0.2772 | 0.5978 | 0.8000 | 0.0286 |
| unsw_to_cic | 5_core | SVM (RBF+Platt) | Uncalibrated (τ=0.5) | 0.6666 | 0.4733 | 0.7243 | 0.5507 | 0.5000 |
| unsw_to_cic | 5_core | SVM (RBF+Platt) | Platt (τ=0.5) | 0.6724 | 0.4838 | 0.7314 | 0.5366 | 0.5000 |
| unsw_to_cic | 5_core | SVM (RBF+Platt) | Isotonic (τ=0.5) | 0.6438 | 0.4300 | 0.6951 | 0.6092 | 0.5000 |
| unsw_to_cic | 5_core | SVM (RBF+Platt) | Source-Optimal F1 | 0.6417 | 0.4258 | 0.6922 | 0.6150 | 0.3947 |
| unsw_to_cic | 5_core | SVM (RBF+Platt) | Prevalence-Adjusted (Oracle) | 0.6604 | 0.4617 | 0.7165 | 0.5663 | 0.5000 |
| unsw_to_cic | 5_core | SVM (RBF+Platt) | Target-Optimal MCC (Oracle) | 0.9926 | 0.9886 | 0.9956 | 0.0074 | 0.9238 |
| unsw_to_cic | 5_core | Isolation Forest | Uncalibrated (τ=0.5) | 0.0000 | -0.3831 | 0.3368 | 0.3264 | 0.5000 |
| unsw_to_cic | 5_core | Isolation Forest | Platt (τ=0.5) | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0.5000 |
| unsw_to_cic | 5_core | Isolation Forest | Isotonic (τ=0.5) | 0.0000 | -0.1540 | 0.4491 | 0.1018 | 0.5000 |
| unsw_to_cic | 5_core | Isolation Forest | Source-Optimal F1 | 0.0000 | -0.3795 | 0.3392 | 0.3217 | 0.5001 |
| unsw_to_cic | 5_core | Isolation Forest | Prevalence-Adjusted (Oracle) | 0.6098 | 0.3589 | 0.6473 | 0.7045 | 0.5000 |
| unsw_to_cic | 5_core | Isolation Forest | Target-Optimal MCC (Oracle) | 0.6611 | 0.4619 | 0.7171 | 0.5636 | 0.4967 |
| unsw_to_cic | 5_core | MLP | Uncalibrated (τ=0.5) | 0.2579 | -0.0779 | 0.4666 | 0.4666 | 0.5000 |
| unsw_to_cic | 5_core | MLP | Platt (τ=0.5) | 0.2544 | -0.0836 | 0.4627 | 0.4743 | 0.5000 |
| unsw_to_cic | 5_core | MLP | Isotonic (τ=0.5) | 0.2454 | -0.0744 | 0.4689 | 0.4619 | 0.5000 |
| unsw_to_cic | 5_core | MLP | Source-Optimal F1 | 0.2454 | -0.0742 | 0.4691 | 0.4617 | 0.5096 |
| unsw_to_cic | 5_core | MLP | Prevalence-Adjusted (Oracle) | 0.2502 | -0.1056 | 0.4478 | 0.5042 | 0.5000 |
| unsw_to_cic | 5_core | MLP | Target-Optimal MCC (Oracle) | 0.6932 | 0.4608 | 0.7079 | 0.5808 | 0.2818 |
| unsw_to_cic | 11_si | Random Forest | Uncalibrated (τ=0.5) | 0.0000 | -0.2989 | 0.3918 | 0.2164 | 0.5000 |
| unsw_to_cic | 11_si | Random Forest | Platt (τ=0.5) | 0.0000 | -0.2750 | 0.4064 | 0.1873 | 0.5000 |
| unsw_to_cic | 11_si | Random Forest | Isotonic (τ=0.5) | 0.0000 | -0.4333 | 0.3030 | 0.3941 | 0.5000 |
| unsw_to_cic | 11_si | Random Forest | Source-Optimal F1 | 0.0000 | -0.4333 | 0.3030 | 0.3941 | 0.3560 |
| unsw_to_cic | 11_si | Random Forest | Prevalence-Adjusted (Oracle) | 0.0000 | -0.3187 | 0.3793 | 0.2415 | 0.5000 |
| unsw_to_cic | 11_si | Random Forest | Target-Optimal MCC (Oracle) | 0.5419 | 0.1501 | 0.5348 | 0.9262 | 0.0252 |
| unsw_to_cic | 11_si | XGBoost | Uncalibrated (τ=0.5) | 0.0000 | -0.2889 | 0.3980 | 0.2040 | 0.5000 |
| unsw_to_cic | 11_si | XGBoost | Platt (τ=0.5) | 0.0000 | -0.2880 | 0.3986 | 0.2029 | 0.5000 |
| unsw_to_cic | 11_si | XGBoost | Isotonic (τ=0.5) | 0.0000 | -0.3050 | 0.3880 | 0.2240 | 0.5000 |
| unsw_to_cic | 11_si | XGBoost | Source-Optimal F1 | 0.0000 | -0.3029 | 0.3893 | 0.2213 | 0.4489 |
| unsw_to_cic | 11_si | XGBoost | Prevalence-Adjusted (Oracle) | 0.0000 | -0.2957 | 0.3938 | 0.2124 | 0.5000 |
| unsw_to_cic | 11_si | XGBoost | Target-Optimal MCC (Oracle) | 0.6195 | 0.3802 | 0.6615 | 0.6763 | 0.0279 |
| unsw_to_cic | 11_si | LightGBM | Uncalibrated (τ=0.5) | 0.0000 | -0.3261 | 0.3746 | 0.2509 | 0.5000 |
| unsw_to_cic | 11_si | LightGBM | Platt (τ=0.5) | 0.0000 | -0.3146 | 0.3819 | 0.2362 | 0.5000 |
| unsw_to_cic | 11_si | LightGBM | Isotonic (τ=0.5) | 0.0000 | -0.2404 | 0.4264 | 0.1472 | 0.5000 |
| unsw_to_cic | 11_si | LightGBM | Source-Optimal F1 | 0.0000 | -0.1956 | 0.4496 | 0.1007 | 0.7287 |
| unsw_to_cic | 11_si | LightGBM | Prevalence-Adjusted (Oracle) | 0.0000 | -0.3419 | 0.3643 | 0.2714 | 0.5000 |
| unsw_to_cic | 11_si | LightGBM | Target-Optimal MCC (Oracle) | 0.6019 | 0.3392 | 0.6360 | 0.7236 | 0.0320 |
| unsw_to_cic | 11_si | CatBoost | Uncalibrated (τ=0.5) | 0.0000 | -0.3256 | 0.3748 | 0.2504 | 0.5000 |
| unsw_to_cic | 11_si | CatBoost | Platt (τ=0.5) | 0.0000 | -0.3063 | 0.3871 | 0.2258 | 0.5000 |
| unsw_to_cic | 11_si | CatBoost | Isotonic (τ=0.5) | 0.0000 | -0.3153 | 0.3808 | 0.2384 | 0.5000 |
| unsw_to_cic | 11_si | CatBoost | Source-Optimal F1 | 0.0000 | -0.3135 | 0.3819 | 0.2362 | 0.5457 |
| unsw_to_cic | 11_si | CatBoost | Prevalence-Adjusted (Oracle) | 0.0000 | -0.3345 | 0.3690 | 0.2619 | 0.5000 |
| unsw_to_cic | 11_si | CatBoost | Target-Optimal MCC (Oracle) | 0.5727 | 0.2642 | 0.5890 | 0.8191 | 0.0241 |
| unsw_to_cic | 11_si | SVM (RBF+Platt) | Uncalibrated (τ=0.5) | 0.0002 | -0.1085 | 0.4837 | 0.0328 | 0.5000 |
| unsw_to_cic | 11_si | SVM (RBF+Platt) | Platt (τ=0.5) | 0.0002 | -0.1083 | 0.4837 | 0.0327 | 0.5000 |
| unsw_to_cic | 11_si | SVM (RBF+Platt) | Isotonic (τ=0.5) | 0.0003 | -0.1091 | 0.4835 | 0.0332 | 0.5000 |
| unsw_to_cic | 11_si | SVM (RBF+Platt) | Source-Optimal F1 | 0.0003 | -0.1091 | 0.4835 | 0.0332 | 0.3974 |
| unsw_to_cic | 11_si | SVM (RBF+Platt) | Prevalence-Adjusted (Oracle) | 0.0003 | -0.1085 | 0.4837 | 0.0328 | 0.5000 |
| unsw_to_cic | 11_si | SVM (RBF+Platt) | Target-Optimal MCC (Oracle) | 0.5252 | 0.0337 | 0.5016 | 0.9968 | 0.1724 |
| unsw_to_cic | 11_si | Isolation Forest | Uncalibrated (τ=0.5) | 0.0000 | -0.3599 | 0.3511 | 0.2977 | 0.5000 |
| unsw_to_cic | 11_si | Isolation Forest | Platt (τ=0.5) | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0.5000 |
| unsw_to_cic | 11_si | Isolation Forest | Isotonic (τ=0.5) | 0.0000 | -0.2077 | 0.4410 | 0.1179 | 0.5000 |
| unsw_to_cic | 11_si | Isolation Forest | Source-Optimal F1 | 0.0000 | -0.3196 | 0.3758 | 0.2484 | 0.5006 |
| unsw_to_cic | 11_si | Isolation Forest | Prevalence-Adjusted (Oracle) | 0.6103 | 0.3601 | 0.6481 | 0.7029 | 0.5000 |
| unsw_to_cic | 11_si | Isolation Forest | Target-Optimal MCC (Oracle) | 0.6500 | 0.4405 | 0.7026 | 0.5924 | 0.4935 |
| unsw_to_cic | 11_si | MLP | Uncalibrated (τ=0.5) | 0.0004 | -0.2646 | 0.4011 | 0.1981 | 0.5000 |
| unsw_to_cic | 11_si | MLP | Platt (τ=0.5) | 0.0005 | -0.2692 | 0.3982 | 0.2040 | 0.5000 |
| unsw_to_cic | 11_si | MLP | Isotonic (τ=0.5) | 0.0005 | -0.2441 | 0.4157 | 0.1690 | 0.5000 |
| unsw_to_cic | 11_si | MLP | Source-Optimal F1 | 0.0005 | -0.2465 | 0.4140 | 0.1723 | 0.4864 |
| unsw_to_cic | 11_si | MLP | Prevalence-Adjusted (Oracle) | 0.0005 | -0.2790 | 0.3919 | 0.2165 | 0.5000 |
| unsw_to_cic | 11_si | MLP | Target-Optimal MCC (Oracle) | 0.7406 | 0.5100 | 0.7569 | 0.4856 | 0.0036 |
| cic_to_unsw | 5_core | Random Forest | Uncalibrated (τ=0.5) | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0.5000 |
| cic_to_unsw | 5_core | Random Forest | Platt (τ=0.5) | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0.5000 |
| cic_to_unsw | 5_core | Random Forest | Isotonic (τ=0.5) | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0.5000 |
| cic_to_unsw | 5_core | Random Forest | Source-Optimal F1 | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0.5700 |
| cic_to_unsw | 5_core | Random Forest | Prevalence-Adjusted (Oracle) | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0.5000 |
| cic_to_unsw | 5_core | Random Forest | Target-Optimal MCC (Oracle) | 0.3384 | 0.1658 | 0.5731 | 0.1253 | 0.0089 |
| cic_to_unsw | 5_core | XGBoost | Uncalibrated (τ=0.5) | 0.0001 | 0.0024 | 0.5000 | 0.0000 | 0.5000 |
| cic_to_unsw | 5_core | XGBoost | Platt (τ=0.5) | 0.0001 | 0.0024 | 0.5000 | 0.0000 | 0.5000 |
| cic_to_unsw | 5_core | XGBoost | Isotonic (τ=0.5) | 0.0001 | 0.0024 | 0.5000 | 0.0000 | 0.5000 |
| cic_to_unsw | 5_core | XGBoost | Source-Optimal F1 | 0.0001 | 0.0024 | 0.5000 | 0.0000 | 0.8798 |
| cic_to_unsw | 5_core | XGBoost | Prevalence-Adjusted (Oracle) | 0.0001 | 0.0024 | 0.5000 | 0.0000 | 0.5000 |
| cic_to_unsw | 5_core | XGBoost | Target-Optimal MCC (Oracle) | 0.5274 | 0.3269 | 0.6547 | 0.1714 | 0.0013 |
| cic_to_unsw | 5_core | LightGBM | Uncalibrated (τ=0.5) | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0.5000 |
| cic_to_unsw | 5_core | LightGBM | Platt (τ=0.5) | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0.5000 |
| cic_to_unsw | 5_core | LightGBM | Isotonic (τ=0.5) | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0.5000 |
| cic_to_unsw | 5_core | LightGBM | Source-Optimal F1 | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0.8397 |
| cic_to_unsw | 5_core | LightGBM | Prevalence-Adjusted (Oracle) | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0.5000 |
| cic_to_unsw | 5_core | LightGBM | Target-Optimal MCC (Oracle) | 0.5792 | 0.3030 | 0.6546 | 0.5331 | 0.0000 |
| cic_to_unsw | 5_core | CatBoost | Uncalibrated (τ=0.5) | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0.5000 |
| cic_to_unsw | 5_core | CatBoost | Platt (τ=0.5) | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0.5000 |
| cic_to_unsw | 5_core | CatBoost | Isotonic (τ=0.5) | 0.0000 | -0.0015 | 0.5000 | 0.0000 | 0.5000 |
| cic_to_unsw | 5_core | CatBoost | Source-Optimal F1 | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0.5916 |
| cic_to_unsw | 5_core | CatBoost | Prevalence-Adjusted (Oracle) | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0.5000 |
| cic_to_unsw | 5_core | CatBoost | Target-Optimal MCC (Oracle) | 0.5429 | 0.3655 | 0.6681 | 0.1410 | 0.0033 |
| cic_to_unsw | 5_core | SVM (RBF+Platt) | Uncalibrated (τ=0.5) | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0.5000 |
| cic_to_unsw | 5_core | SVM (RBF+Platt) | Platt (τ=0.5) | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0.5000 |
| cic_to_unsw | 5_core | SVM (RBF+Platt) | Isotonic (τ=0.5) | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0.5000 |
| cic_to_unsw | 5_core | SVM (RBF+Platt) | Source-Optimal F1 | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0.9775 |
| cic_to_unsw | 5_core | SVM (RBF+Platt) | Prevalence-Adjusted (Oracle) | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0.5000 |
| cic_to_unsw | 5_core | SVM (RBF+Platt) | Target-Optimal MCC (Oracle) | 0.6196 | 0.4069 | 0.6944 | 0.5876 | 0.0000 |
| cic_to_unsw | 5_core | Isolation Forest | Uncalibrated (τ=0.5) | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0.5000 |
| cic_to_unsw | 5_core | Isolation Forest | Platt (τ=0.5) | 0.5282 | 0.3302 | 0.6558 | 0.1678 | 0.5000 |
| cic_to_unsw | 5_core | Isolation Forest | Isotonic (τ=0.5) | 0.0003 | 0.0048 | 0.5001 | 0.0000 | 0.5000 |
| cic_to_unsw | 5_core | Isolation Forest | Source-Optimal F1 | 0.0003 | 0.0048 | 0.5001 | 0.0000 | 0.4998 |
| cic_to_unsw | 5_core | Isolation Forest | Prevalence-Adjusted (Oracle) | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0.5000 |
| cic_to_unsw | 5_core | Isolation Forest | Target-Optimal MCC (Oracle) | 0.6832 | 0.5183 | 0.7674 | 0.4363 | 0.4656 |
| cic_to_unsw | 5_core | MLP | Uncalibrated (τ=0.5) | 0.0001 | 0.0024 | 0.5000 | 0.0000 | 0.5000 |
| cic_to_unsw | 5_core | MLP | Platt (τ=0.5) | 0.0001 | 0.0024 | 0.5000 | 0.0000 | 0.5000 |
| cic_to_unsw | 5_core | MLP | Isotonic (τ=0.5) | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0.5000 |
| cic_to_unsw | 5_core | MLP | Source-Optimal F1 | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0.9362 |
| cic_to_unsw | 5_core | MLP | Prevalence-Adjusted (Oracle) | 0.0001 | 0.0069 | 0.5000 | 0.0000 | 0.5000 |
| cic_to_unsw | 5_core | MLP | Target-Optimal MCC (Oracle) | 0.7643 | 0.6464 | 0.8427 | 0.2817 | 0.0008 |
| cic_to_unsw | 11_si | Random Forest | Uncalibrated (τ=0.5) | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0.5000 |
| cic_to_unsw | 11_si | Random Forest | Platt (τ=0.5) | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0.5000 |
| cic_to_unsw | 11_si | Random Forest | Isotonic (τ=0.5) | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0.5000 |
| cic_to_unsw | 11_si | Random Forest | Source-Optimal F1 | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0.5660 |
| cic_to_unsw | 11_si | Random Forest | Prevalence-Adjusted (Oracle) | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0.5000 |
| cic_to_unsw | 11_si | Random Forest | Target-Optimal MCC (Oracle) | 0.1081 | 0.0318 | 0.5095 | 0.0853 | 0.0320 |
| cic_to_unsw | 11_si | XGBoost | Uncalibrated (τ=0.5) | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0.5000 |
| cic_to_unsw | 11_si | XGBoost | Platt (τ=0.5) | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0.5000 |
| cic_to_unsw | 11_si | XGBoost | Isotonic (τ=0.5) | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0.5000 |
| cic_to_unsw | 11_si | XGBoost | Source-Optimal F1 | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0.6438 |
| cic_to_unsw | 11_si | XGBoost | Prevalence-Adjusted (Oracle) | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0.5000 |
| cic_to_unsw | 11_si | XGBoost | Target-Optimal MCC (Oracle) | 0.5745 | 0.3165 | 0.6313 | 0.7239 | 0.0002 |
| cic_to_unsw | 11_si | LightGBM | Uncalibrated (τ=0.5) | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0.5000 |
| cic_to_unsw | 11_si | LightGBM | Platt (τ=0.5) | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0.5000 |
| cic_to_unsw | 11_si | LightGBM | Isotonic (τ=0.5) | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0.5000 |
| cic_to_unsw | 11_si | LightGBM | Source-Optimal F1 | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0.8373 |
| cic_to_unsw | 11_si | LightGBM | Prevalence-Adjusted (Oracle) | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0.5000 |
| cic_to_unsw | 11_si | LightGBM | Target-Optimal MCC (Oracle) | 0.4210 | 0.1229 | 0.5620 | 0.3055 | 0.0000 |
| cic_to_unsw | 11_si | CatBoost | Uncalibrated (τ=0.5) | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0.5000 |
| cic_to_unsw | 11_si | CatBoost | Platt (τ=0.5) | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0.5000 |
| cic_to_unsw | 11_si | CatBoost | Isotonic (τ=0.5) | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0.5000 |
| cic_to_unsw | 11_si | CatBoost | Source-Optimal F1 | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0.7972 |
| cic_to_unsw | 11_si | CatBoost | Prevalence-Adjusted (Oracle) | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0.5000 |
| cic_to_unsw | 11_si | CatBoost | Target-Optimal MCC (Oracle) | 0.6393 | 0.4233 | 0.7194 | 0.4046 | 0.0002 |
| cic_to_unsw | 11_si | SVM (RBF+Platt) | Uncalibrated (τ=0.5) | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0.5000 |
| cic_to_unsw | 11_si | SVM (RBF+Platt) | Platt (τ=0.5) | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0.5000 |
| cic_to_unsw | 11_si | SVM (RBF+Platt) | Isotonic (τ=0.5) | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0.5000 |
| cic_to_unsw | 11_si | SVM (RBF+Platt) | Source-Optimal F1 | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0.9945 |
| cic_to_unsw | 11_si | SVM (RBF+Platt) | Prevalence-Adjusted (Oracle) | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0.5000 |
| cic_to_unsw | 11_si | SVM (RBF+Platt) | Target-Optimal MCC (Oracle) | 0.7085 | 0.5601 | 0.7931 | 0.3861 | 0.0040 |
| cic_to_unsw | 11_si | Isolation Forest | Uncalibrated (τ=0.5) | 0.6676 | 0.4899 | 0.7501 | 0.4618 | 0.5000 |
| cic_to_unsw | 11_si | Isolation Forest | Platt (τ=0.5) | 0.5170 | 0.3032 | 0.6452 | 0.1908 | 0.5000 |
| cic_to_unsw | 11_si | Isolation Forest | Isotonic (τ=0.5) | 0.6432 | 0.4468 | 0.7302 | 0.4125 | 0.5000 |
| cic_to_unsw | 11_si | Isolation Forest | Source-Optimal F1 | 0.6646 | 0.4854 | 0.7477 | 0.4678 | 0.5002 |
| cic_to_unsw | 11_si | Isolation Forest | Prevalence-Adjusted (Oracle) | 0.0000 | 0.0000 | 0.5000 | 0.0000 | 0.5000 |
| cic_to_unsw | 11_si | Isolation Forest | Target-Optimal MCC (Oracle) | 0.6907 | 0.5271 | 0.7747 | 0.4057 | 0.5023 |
| cic_to_unsw | 11_si | MLP | Uncalibrated (τ=0.5) | 0.0003 | -0.0111 | 0.4997 | 0.0007 | 0.5000 |
| cic_to_unsw | 11_si | MLP | Platt (τ=0.5) | 0.0003 | -0.0111 | 0.4997 | 0.0007 | 0.5000 |
| cic_to_unsw | 11_si | MLP | Isotonic (τ=0.5) | 0.0002 | -0.0066 | 0.4998 | 0.0004 | 0.5000 |
| cic_to_unsw | 11_si | MLP | Source-Optimal F1 | 0.0002 | -0.0066 | 0.4998 | 0.0004 | 0.7058 |
| cic_to_unsw | 11_si | MLP | Prevalence-Adjusted (Oracle) | 0.0002 | -0.0076 | 0.4998 | 0.0004 | 0.5000 |
| cic_to_unsw | 11_si | MLP | Target-Optimal MCC (Oracle) | 0.7481 | 0.6220 | 0.8290 | 0.3119 | 0.1965 |

### Table 9: Strictly Unsupervised Domain Adaptation (Quantile vs CORAL)

| Direction | Schema | Model | Uncal F1/MCC | Quantile F1/MCC | Quantile ROC | CORAL F1/MCC | CORAL ROC | CORAL FPR |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| unsw_to_cic | 5_core | Random Forest | 0.0000 / -0.3032 | 0.0000 / -0.3376 | 0.3506 | 0.0000 / +0.0000 | 0.8011 | 0.0000 |
| unsw_to_cic | 5_core | XGBoost | 0.0000 / -0.2889 | 0.0000 / -0.2858 | 0.5905 | 0.0000 / +0.0000 | 0.8394 | 0.0000 |
| unsw_to_cic | 5_core | LightGBM | 0.0000 / -0.3261 | 0.0000 / -0.3650 | 0.4861 | 0.0000 / +0.0000 | 0.2693 | 0.0000 |
| unsw_to_cic | 5_core | CatBoost | 0.0000 / -0.3406 | 0.0000 / -0.2787 | 0.4743 | 0.0000 / -0.0005 | 0.1047 | 0.0000 |
| unsw_to_cic | 5_core | SVM (RBF+Platt) | 0.6666 / +0.4733 | 0.0000 / -0.0296 | 0.5830 | 0.0000 / +0.0000 | 0.9290 | 0.0000 |
| unsw_to_cic | 5_core | Isolation Forest | 0.0000 / -0.3831 | 0.0003 / -0.3833 | 0.0195 | 0.0000 / +0.0000 | 0.8389 | 0.0000 |
| unsw_to_cic | 5_core | MLP | 0.2579 / -0.0779 | 0.0000 / -0.0181 | 0.0204 | 0.0000 / -0.0178 | 0.8718 | 0.0009 |
| unsw_to_cic | 11_si | Random Forest | 0.0000 / -0.2989 | 0.0000 / -0.2848 | 0.3959 | 0.0000 / -0.0311 | 0.3976 | 0.0041 |
| unsw_to_cic | 11_si | XGBoost | 0.0000 / -0.2889 | 0.0000 / -0.2858 | 0.5905 | 0.0000 / +0.0000 | 0.7561 | 0.0000 |
| unsw_to_cic | 11_si | LightGBM | 0.0000 / -0.3261 | 0.0000 / -0.3650 | 0.4861 | 0.0000 / -0.0832 | 0.0191 | 0.0192 |
| unsw_to_cic | 11_si | CatBoost | 0.0000 / -0.3256 | 0.0000 / -0.2952 | 0.4709 | 0.0000 / -0.0065 | 0.1602 | 0.0002 |
| unsw_to_cic | 11_si | SVM (RBF+Platt) | 0.0002 / -0.1085 | 0.0000 / -0.1636 | 0.0514 | 0.0000 / +0.0000 | 0.9975 | 0.0000 |
| unsw_to_cic | 11_si | Isolation Forest | 0.0000 / -0.3599 | 0.0004 / -0.4496 | 0.0111 | 0.0000 / +0.0000 | 0.9971 | 0.0000 |
| unsw_to_cic | 11_si | MLP | 0.0004 / -0.2646 | 0.0002 / -0.3674 | 0.0336 | 0.0012 / -0.0037 | 0.4726 | 0.0006 |
| cic_to_unsw | 5_core | Random Forest | 0.0000 / +0.0000 | 0.0001 / +0.0024 | 0.6895 | 0.0000 / -0.0352 | 0.6885 | 0.0151 |
| cic_to_unsw | 5_core | XGBoost | 0.0001 / +0.0024 | 0.4805 / +0.2165 | 0.7572 | 0.6055 / +0.3693 | 0.7856 | 0.5869 |
| cic_to_unsw | 5_core | LightGBM | 0.0000 / +0.0000 | 0.4762 / +0.2040 | 0.7704 | 0.6012 / +0.3649 | 0.7426 | 0.6164 |
| cic_to_unsw | 5_core | CatBoost | 0.0000 / +0.0000 | 0.3506 / +0.1230 | 0.7269 | 0.6163 / +0.3920 | 0.7630 | 0.4363 |
| cic_to_unsw | 5_core | SVM (RBF+Platt) | 0.0000 / +0.0000 | 0.0032 / -0.0969 | 0.6664 | 0.6967 / +0.5401 | 0.7690 | 0.4069 |
| cic_to_unsw | 5_core | Isolation Forest | 0.0000 / +0.0000 | 0.0465 / -0.2471 | 0.3546 | 0.0000 / +0.0000 | 0.6692 | 0.0000 |
| cic_to_unsw | 5_core | MLP | 0.0001 / +0.0024 | 0.5073 / +0.2822 | 0.7391 | 0.6612 / +0.4808 | 0.7577 | 0.4809 |
| cic_to_unsw | 11_si | Random Forest | 0.0000 / +0.0000 | 0.0000 / +0.0000 | 0.7596 | 0.0000 / +0.0000 | 0.7664 | 0.0000 |
| cic_to_unsw | 11_si | XGBoost | 0.0000 / +0.0000 | 0.0000 / +0.0000 | 0.6970 | 0.0000 / +0.0000 | 0.7544 | 0.0000 |
| cic_to_unsw | 11_si | LightGBM | 0.0000 / +0.0000 | 0.0551 / +0.0913 | 0.7825 | 0.0000 / +0.0000 | 0.7452 | 0.0000 |
| cic_to_unsw | 11_si | CatBoost | 0.0000 / +0.0000 | 0.0000 / +0.0000 | 0.7805 | 0.0000 / +0.0000 | 0.7864 | 0.0000 |
| cic_to_unsw | 11_si | SVM (RBF+Platt) | 0.0000 / +0.0000 | 0.0000 / +0.0000 | 0.5587 | 0.6218 / +0.4117 | 0.7531 | 0.5838 |
| cic_to_unsw | 11_si | Isolation Forest | 0.6676 / +0.4899 | 0.0000 / +0.0000 | 0.3989 | 0.0000 / +0.0000 | 0.5569 | 0.0000 |
| cic_to_unsw | 11_si | MLP | 0.0003 / -0.0111 | 0.0003 / -0.0236 | 0.7216 | 0.6256 / +0.4179 | 0.7694 | 0.5723 |

### Table 10: Generalization to DoS / DDoS Cross-Dataset Transfer

| Strategy | Schema | All-Pos F1 | Model | F1 | MCC | BA | ROC-AUC | FPR |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| dos_unsw_to_cic | 5_core | 0.5000 | Random Forest | 0.3252 ± 0.0275 | -0.0405 | 0.4791 | 0.4980 | 0.3849 |
| dos_unsw_to_cic | 5_core | 0.5000 | XGBoost | 0.3179 ± 0.0000 | -0.0949 | 0.4501 | 0.4098 | 0.4641 |
| dos_unsw_to_cic | 5_core | 0.5000 | LightGBM | 0.3201 ± 0.0000 | -0.1099 | 0.4419 | 0.4865 | 0.4955 |
| dos_unsw_to_cic | 5_core | 0.5000 | CatBoost | 0.5685 ± 0.0417 | 0.2841 | 0.6483 | 0.6927 | 0.4879 |
| dos_unsw_to_cic | 5_core | 0.5000 | SVM (RBF+Platt) | 0.0375 ± 0.0000 | -0.3454 | 0.3433 | 0.1362 | 0.3458 |
| dos_unsw_to_cic | 5_core | 0.5000 | Isolation Forest | 0.0000 ± 0.0000 | -0.0573 | 0.4905 | 0.2126 | 0.0189 |
| dos_unsw_to_cic | 5_core | 0.5000 | MLP | 0.0972 ± 0.0048 | -0.1668 | 0.4344 | 0.1955 | 0.2028 |
| dos_unsw_to_cic | 11_si | 0.5000 | Random Forest | 0.3100 ± 0.0469 | -0.0424 | 0.4786 | 0.5086 | 0.3574 |
| dos_unsw_to_cic | 11_si | 0.5000 | XGBoost | 0.3179 ± 0.0000 | -0.0949 | 0.4501 | 0.4098 | 0.4641 |
| dos_unsw_to_cic | 11_si | 0.5000 | LightGBM | 0.3201 ± 0.0000 | -0.1099 | 0.4419 | 0.4865 | 0.4955 |
| dos_unsw_to_cic | 11_si | 0.5000 | CatBoost | 0.4874 ± 0.1291 | 0.1611 | 0.5854 | 0.6096 | 0.4534 |
| dos_unsw_to_cic | 11_si | 0.5000 | SVM (RBF+Platt) | 0.0000 ± 0.0000 | -0.0214 | 0.4993 | 0.5290 | 0.0014 |
| dos_unsw_to_cic | 11_si | 0.5000 | Isolation Forest | 0.0000 ± 0.0000 | -0.0283 | 0.4974 | 0.2235 | 0.0051 |
| dos_unsw_to_cic | 11_si | 0.5000 | MLP | 0.1288 ± 0.2804 | 0.0562 | 0.5392 | 0.2549 | 0.1177 |
| dos_cic_to_unsw | 5_core | 0.5000 | Random Forest | 0.0002 ± 0.0000 | -0.0145 | 0.4996 | 0.3620 | 0.0009 |
| dos_cic_to_unsw | 5_core | 0.5000 | XGBoost | 0.0016 ± 0.0000 | -0.0058 | 0.4998 | 0.7425 | 0.0012 |
| dos_cic_to_unsw | 5_core | 0.5000 | LightGBM | 0.0029 ± 0.0000 | -0.0098 | 0.4995 | 0.7387 | 0.0024 |
| dos_cic_to_unsw | 5_core | 0.5000 | CatBoost | 0.0010 ± 0.0001 | 0.0012 | 0.5000 | 0.6326 | 0.0005 |
| dos_cic_to_unsw | 5_core | 0.5000 | SVM (RBF+Platt) | 0.0697 ± 0.0000 | -0.0621 | 0.4840 | 0.4124 | 0.0734 |
| dos_cic_to_unsw | 5_core | 0.5000 | Isolation Forest | 0.6172 ± 0.0374 | 0.3813 | 0.6970 | 0.7496 | 0.4082 |
| dos_cic_to_unsw | 5_core | 0.5000 | MLP | 0.0724 ± 0.0038 | -0.0500 | 0.4873 | 0.4308 | 0.0680 |
| dos_cic_to_unsw | 11_si | 0.5000 | Random Forest | 0.0000 ± 0.0000 | 0.0000 | 0.5000 | 0.3345 | 0.0000 |
| dos_cic_to_unsw | 11_si | 0.5000 | XGBoost | 0.0000 ± 0.0000 | 0.0000 | 0.5000 | 0.7415 | 0.0000 |
| dos_cic_to_unsw | 11_si | 0.5000 | LightGBM | 0.0000 ± 0.0000 | 0.0000 | 0.5000 | 0.7614 | 0.0000 |
| dos_cic_to_unsw | 11_si | 0.5000 | CatBoost | 0.0000 ± 0.0000 | 0.0000 | 0.5000 | 0.5051 | 0.0000 |
| dos_cic_to_unsw | 11_si | 0.5000 | SVM (RBF+Platt) | 0.0000 ± 0.0000 | 0.0000 | 0.5000 | 0.5328 | 0.0000 |
| dos_cic_to_unsw | 11_si | 0.5000 | Isolation Forest | 0.5673 ± 0.0133 | 0.2767 | 0.6327 | 0.7407 | 0.6210 |
| dos_cic_to_unsw | 11_si | 0.5000 | MLP | 0.0000 ± 0.0000 | -0.0022 | 0.5000 | 0.4646 | 0.0000 |
| dos_unsw_to_ton | 5_core | 0.5714 | Random Forest | 0.4142 ± 0.0100 | 0.3259 | 0.6158 | 0.7409 | 0.0486 |
| dos_unsw_to_ton | 5_core | 0.5714 | XGBoost | 0.6214 ± 0.0000 | 0.4729 | 0.7110 | 0.7851 | 0.0886 |
| dos_unsw_to_ton | 5_core | 0.5714 | LightGBM | 0.5890 ± 0.0000 | 0.4411 | 0.6925 | 0.8797 | 0.0868 |
| dos_unsw_to_ton | 5_core | 0.5714 | CatBoost | 0.3211 ± 0.0465 | -0.2766 | 0.3655 | 0.3871 | 0.6319 |
| dos_unsw_to_ton | 5_core | 0.5714 | SVM (RBF+Platt) | 0.1004 ± 0.0000 | -0.0506 | 0.4863 | 0.8226 | 0.0871 |
| dos_unsw_to_ton | 5_core | 0.5714 | Isolation Forest | 0.0132 ± 0.0153 | -0.0725 | 0.4884 | 0.4173 | 0.0304 |
| dos_unsw_to_ton | 5_core | 0.5714 | MLP | 0.3905 ± 0.0671 | 0.2934 | 0.6041 | 0.6441 | 0.0567 |
| dos_unsw_to_ton | 11_si | 0.5714 | Random Forest | 0.4169 ± 0.0208 | 0.3127 | 0.6139 | 0.7578 | 0.0591 |
| dos_unsw_to_ton | 11_si | 0.5714 | XGBoost | 0.6214 ± 0.0000 | 0.4729 | 0.7110 | 0.7851 | 0.0886 |
| dos_unsw_to_ton | 11_si | 0.5714 | LightGBM | 0.5890 ± 0.0000 | 0.4411 | 0.6925 | 0.8797 | 0.0868 |
| dos_unsw_to_ton | 11_si | 0.5714 | CatBoost | 0.3505 ± 0.0796 | -0.1688 | 0.4178 | 0.4285 | 0.5316 |
| dos_unsw_to_ton | 11_si | 0.5714 | SVM (RBF+Platt) | 0.1016 ± 0.0000 | -0.0510 | 0.4861 | 0.8149 | 0.0885 |
| dos_unsw_to_ton | 11_si | 0.5714 | Isolation Forest | 0.0211 ± 0.0353 | -0.0722 | 0.4902 | 0.4181 | 0.0313 |
| dos_unsw_to_ton | 11_si | 0.5714 | MLP | 0.4012 ± 0.0763 | 0.2874 | 0.6060 | 0.6551 | 0.0672 |
| dos_cic_to_ton | 5_core | 0.5714 | Random Forest | 0.0581 ± 0.0607 | 0.0718 | 0.5114 | 0.5654 | 0.0084 |
| dos_cic_to_ton | 5_core | 0.5714 | XGBoost | 0.0007 ± 0.0000 | -0.0253 | 0.4990 | 0.4448 | 0.0024 |
| dos_cic_to_ton | 5_core | 0.5714 | LightGBM | 0.0016 ± 0.0000 | -0.0121 | 0.4995 | 0.2838 | 0.0017 |
| dos_cic_to_ton | 5_core | 0.5714 | CatBoost | 0.0017 ± 0.0012 | -0.0231 | 0.4986 | 0.3694 | 0.0036 |
| dos_cic_to_ton | 5_core | 0.5714 | SVM (RBF+Platt) | 0.0003 ± 0.0000 | -0.0446 | 0.4974 | 0.8547 | 0.0053 |
| dos_cic_to_ton | 5_core | 0.5714 | Isolation Forest | 0.3033 ± 0.0010 | -0.5173 | 0.2600 | 0.3636 | 0.8999 |
| dos_cic_to_ton | 5_core | 0.5714 | MLP | 0.5777 ± 0.0069 | 0.4464 | 0.6893 | 0.7891 | 0.0705 |
| dos_cic_to_ton | 11_si | 0.5714 | Random Forest | 0.0000 ± 0.0000 | 0.0000 | 0.5000 | 0.4806 | 0.0000 |
| dos_cic_to_ton | 11_si | 0.5714 | XGBoost | 0.0000 ± 0.0000 | 0.0000 | 0.5000 | 0.1167 | 0.0000 |
| dos_cic_to_ton | 11_si | 0.5714 | LightGBM | 0.0000 ± 0.0000 | 0.0000 | 0.5000 | 0.2321 | 0.0000 |
| dos_cic_to_ton | 11_si | 0.5714 | CatBoost | 0.0000 ± 0.0000 | 0.0000 | 0.5000 | 0.4478 | 0.0000 |
| dos_cic_to_ton | 11_si | 0.5714 | SVM (RBF+Platt) | 0.0000 ± 0.0000 | 0.0000 | 0.5000 | 0.5981 | 0.0000 |
| dos_cic_to_ton | 11_si | 0.5714 | Isolation Forest | 0.3048 ± 0.0042 | -0.5314 | 0.2562 | 0.3360 | 0.9139 |
| dos_cic_to_ton | 11_si | 0.5714 | MLP | 0.5249 ± 0.0804 | 0.4087 | 0.6656 | 0.6487 | 0.0614 |

### Table 11: 1,000-Resample 5-Seed Pooled / IP-Cluster Bootstrap 95% CIs

| Strategy (5-Core) | Model | F1 95% Pooled/Cluster CI | MCC 95% Pooled/Cluster CI | Unique-Flow MCC 95% CI |
| --- | --- | --- | --- | --- |
| unsw_to_cic | Random Forest | [0.0000, 0.0001] | [-0.3073, -0.2993] | [-0.0399, -0.0387] |
| unsw_to_cic | XGBoost | [0.0000, 0.0000] | [-0.2932, -0.2849] | [-0.0382, -0.0370] |
| unsw_to_cic | LightGBM | [0.0000, 0.0000] | [-0.3304, -0.3219] | [-0.0432, -0.0420] |
| unsw_to_cic | CatBoost | [0.0000, 0.0000] | [-0.3447, -0.3363] | [-0.0461, -0.0450] |
| unsw_to_cic | SVM (RBF+Platt) | [0.6639, 0.6691] | [+0.4682, +0.4778] | [+0.0564, +0.0606] |
| unsw_to_cic | Isolation Forest | [0.0000, 0.0000] | [-0.3868, -0.3790] | [-0.0496, -0.0485] |
| unsw_to_cic | MLP | [0.2570, 0.2588] | [-0.0809, -0.0746] | [-0.0144, -0.0123] |
| cic_to_unsw | Random Forest | [0.0000, 0.0000] | [+0.0000, +0.0000] | [+0.0000, +0.0000] |
| cic_to_unsw | XGBoost | [0.0000, 0.0004] | [-0.0059, +0.0120] | [-0.0053, +0.0178] |
| cic_to_unsw | LightGBM | [0.0000, 0.0000] | [+0.0000, +0.0000] | [+0.0000, +0.0000] |
| cic_to_unsw | CatBoost | [0.0000, 0.0000] | [+0.0000, +0.0000] | [+0.0000, +0.0000] |
| cic_to_unsw | SVM (RBF+Platt) | [0.0000, 0.0000] | [+0.0000, +0.0000] | [+0.0000, +0.0000] |
| cic_to_unsw | Isolation Forest | [0.0000, 0.0000] | [+0.0000, +0.0000] | [+0.0000, +0.0000] |
| cic_to_unsw | MLP | [0.0000, 0.0004] | [-0.0059, +0.0120] | [-0.0053, +0.0178] |
| time_wise | Random Forest | [0.9674, 0.9704] | [+0.9511, +0.9555] | [+0.7462, +0.8136] |
| time_wise | XGBoost | [0.9817, 0.9841] | [+0.9718, +0.9756] | [+0.4523, +0.5326] |
| time_wise | LightGBM | [0.9833, 0.9857] | [+0.9743, +0.9780] | [+0.6955, +0.7637] |
| time_wise | CatBoost | [0.9893, 0.9911] | [+0.9834, +0.9863] | [+0.6293, +0.6988] |
| time_wise | SVM (RBF+Platt) | [0.9843, 0.9872] | [+0.9758, +0.9802] | [+0.4566, +0.4958] |
| time_wise | Isolation Forest | [0.8997, 0.9029] | [+0.8610, +0.8654] | [+0.1059, +0.1471] |
| time_wise | MLP | [0.9812, 0.9839] | [+0.9709, +0.9751] | [+0.4431, +0.4783] |
| host_wise | Random Forest | [0.0000, 0.9179] | [-0.0063, +0.7708] | [+0.3121, +0.4204] |
| host_wise | XGBoost | [0.0000, 0.9184] | [-0.0058, +0.7725] | [+0.3060, +0.4199] |
| host_wise | LightGBM | [0.0000, 0.9185] | [-0.0058, +0.7718] | [+0.3143, +0.4251] |
| host_wise | CatBoost | [0.0000, 0.9183] | [-0.0059, +0.7721] | [+0.3127, +0.4197] |
| host_wise | SVM (RBF+Platt) | [0.0000, 0.8576] | [-0.0057, +0.6461] | [+0.2548, +0.3655] |
| host_wise | Isolation Forest | [0.0000, 0.8288] | [-0.0060, +0.6958] | [-0.0306, +0.0777] |
| host_wise | MLP | [0.0000, 0.8524] | [-0.0041, +0.3892] | [+0.2900, +0.3953] |

### Table 12: Per-Feature Standardized Wasserstein-1 & KS Distribution Shift Diagnostics

| Direction | Feature | Src Mean ± SD | Tgt Mean ± SD | Std Wasserstein-1 | KS Statistic |
| --- | --- | --- | --- | --- | --- |
| unsw_to_cic | flow_rst_ratio | 0.000 ± 0.017 | 0.183 ± 0.237 | 10.5461 | 0.4080 |
| unsw_to_cic | flow_duration | 0.982 ± 4.591 | 9.871 ± 28.751 | 1.9949 | 0.2879 |
| unsw_to_cic | flow_size_mean | 168.676 ± 186.360 | 87.196 ± 151.217 | 0.4410 | 0.4294 |
| unsw_to_cic | flow_packet_count | 44.624 ± 126.541 | 19.343 ± 1684.369 | 0.3194 | 0.4669 |
| unsw_to_cic | flow_bytes | 20714.606 ± 108924.238 | 15196.097 ± 2166497.769 | 0.2355 | 0.5180 |
| unsw_to_cic | flow_interval_mean | 0.837 ± 4.714 | 0.642 ± 3.185 | 0.1301 | 0.2705 |
| unsw_to_cic | flow_size_var | 0.000 ± 0.000 | 68653.461 ± 300073.271 | Undef (const) | 0.5992 |
| unsw_to_cic | flow_ack_ratio | 0.000 ± 0.000 | 0.385 ± 0.369 | Undef (const) | 0.5769 |
| unsw_to_cic | flow_syn_ratio | 0.000 ± 0.000 | 0.201 ± 0.232 | Undef (const) | 0.5532 |
| unsw_to_cic | flow_interval_var | 0.000 ± 0.000 | 30.413 ± 254.420 | Undef (const) | 0.5310 |
| unsw_to_cic | flow_fin_ratio | 0.000 ± 0.000 | 0.024 ± 0.068 | Undef (const) | 0.1863 |
| cic_to_unsw | flow_rst_ratio | 0.253 ± 0.247 | 0.001 ± 0.022 | 1.0252 | 0.5433 |
| cic_to_unsw | flow_packet_count | 9.539 ± 42.633 | 44.670 ± 132.861 | 0.8252 | 0.5052 |
| cic_to_unsw | flow_size_mean | 68.884 ± 140.247 | 168.016 ± 186.067 | 0.7082 | 0.5536 |
| cic_to_unsw | flow_bytes | 3953.947 ± 44260.174 | 21101.860 ± 122373.324 | 0.3885 | 0.5453 |
| cic_to_unsw | flow_duration | 7.690 ± 25.621 | 1.007 ± 4.668 | 0.2750 | 0.3886 |
| cic_to_unsw | flow_interval_mean | 0.537 ± 3.177 | 0.830 ± 4.686 | 0.1833 | 0.3253 |
| cic_to_unsw | flow_ack_ratio | 0.414 ± 0.330 | 0.000 ± 0.000 | Undef (const) | 0.6742 |
| cic_to_unsw | flow_syn_ratio | 0.268 ± 0.239 | 0.000 ± 0.000 | Undef (const) | 0.6554 |
| cic_to_unsw | flow_size_var | 54802.507 ± 249794.821 | 0.000 ± 0.000 | Undef (const) | 0.4665 |
| cic_to_unsw | flow_interval_var | 25.974 ± 248.158 | 0.000 ± 0.000 | Undef (const) | 0.4147 |
| cic_to_unsw | flow_fin_ratio | 0.019 ± 0.063 | 0.000 ± 0.000 | Undef (const) | 0.1488 |

### Table 13: Permutation ROC-AUC & Tree-Gain Feature Importance

| Strategy | Schema | Model | Rank | Feature | Perm ΔROC-AUC | Norm Tree Gain |
| --- | --- | --- | --- | --- | --- | --- |
| unsw_to_cic | 5_core | XGBoost | 1 | flow_bytes | +0.11493 ± 0.00359 | 0.5530 |
| unsw_to_cic | 5_core | XGBoost | 2 | flow_interval_mean | +0.05513 ± 0.00153 | 0.0344 |
| unsw_to_cic | 5_core | XGBoost | 3 | flow_packet_count | +0.02456 ± 0.00191 | 0.0724 |
| unsw_to_cic | 5_core | XGBoost | 4 | flow_duration | -0.17403 ± 0.00506 | 0.0264 |
| unsw_to_cic | 5_core | XGBoost | 5 | flow_size_mean | -0.21952 ± 0.01063 | 0.3138 |
| unsw_to_cic | 5_core | LightGBM | 1 | flow_interval_mean | +0.04490 ± 0.00202 | 0.1529 |
| unsw_to_cic | 5_core | LightGBM | 2 | flow_packet_count | -0.02801 ± 0.00195 | 0.1071 |
| unsw_to_cic | 5_core | LightGBM | 3 | flow_bytes | -0.02847 ± 0.00270 | 0.2288 |
| unsw_to_cic | 5_core | LightGBM | 4 | flow_duration | -0.08970 ± 0.00282 | 0.2221 |
| unsw_to_cic | 5_core | LightGBM | 5 | flow_size_mean | -0.27430 ± 0.00977 | 0.2891 |
| unsw_to_cic | 5_core | MLP | 1 | flow_size_mean | +0.40568 ± 0.01309 | — |
| unsw_to_cic | 5_core | MLP | 2 | flow_packet_count | +0.07732 ± 0.00280 | — |
| unsw_to_cic | 5_core | MLP | 3 | flow_interval_mean | +0.04902 ± 0.00112 | — |
| unsw_to_cic | 5_core | MLP | 4 | flow_bytes | +0.01113 ± 0.00168 | — |
| unsw_to_cic | 5_core | MLP | 5 | flow_duration | +0.00814 ± 0.00464 | — |
| unsw_to_cic | 11_si | XGBoost | 1 | flow_bytes | +0.11493 ± 0.00359 | 0.5530 |
| unsw_to_cic | 11_si | XGBoost | 2 | flow_interval_mean | +0.05513 ± 0.00153 | 0.0344 |
| unsw_to_cic | 11_si | XGBoost | 3 | flow_packet_count | +0.02456 ± 0.00191 | 0.0724 |
| unsw_to_cic | 11_si | XGBoost | 4 | flow_size_var | +0.00000 ± 0.00000 | 0.0000 |
| unsw_to_cic | 11_si | XGBoost | 5 | flow_interval_var | +0.00000 ± 0.00000 | 0.0000 |
| unsw_to_cic | 11_si | LightGBM | 1 | flow_interval_mean | +0.04490 ± 0.00202 | 0.1529 |
| unsw_to_cic | 11_si | LightGBM | 2 | flow_interval_var | +0.00000 ± 0.00000 | 0.0000 |
| unsw_to_cic | 11_si | LightGBM | 3 | flow_size_var | +0.00000 ± 0.00000 | 0.0000 |
| unsw_to_cic | 11_si | LightGBM | 4 | flow_fin_ratio | +0.00000 ± 0.00000 | 0.0000 |
| unsw_to_cic | 11_si | LightGBM | 5 | flow_rst_ratio | +0.00000 ± 0.00000 | 0.0000 |
| unsw_to_cic | 11_si | MLP | 1 | flow_size_var | +0.41448 ± 0.01208 | — |
| unsw_to_cic | 11_si | MLP | 2 | flow_fin_ratio | -0.00067 ± 0.00041 | — |
| unsw_to_cic | 11_si | MLP | 3 | flow_ack_ratio | -0.00070 ± 0.00028 | — |
| unsw_to_cic | 11_si | MLP | 4 | flow_syn_ratio | -0.00112 ± 0.00021 | — |
| unsw_to_cic | 11_si | MLP | 5 | flow_bytes | -0.00273 ± 0.00087 | — |
| cic_to_unsw | 5_core | XGBoost | 1 | flow_packet_count | +0.09795 ± 0.00470 | 0.0204 |
| cic_to_unsw | 5_core | XGBoost | 2 | flow_duration | +0.09238 ± 0.00733 | 0.8779 |
| cic_to_unsw | 5_core | XGBoost | 3 | flow_interval_mean | -0.00005 ± 0.00136 | 0.0218 |
| cic_to_unsw | 5_core | XGBoost | 4 | flow_size_mean | -0.01212 ± 0.00307 | 0.0035 |
| cic_to_unsw | 5_core | XGBoost | 5 | flow_bytes | -0.05456 ± 0.00261 | 0.0765 |
| cic_to_unsw | 5_core | LightGBM | 1 | flow_duration | +0.23384 ± 0.00277 | 0.4799 |
| cic_to_unsw | 5_core | LightGBM | 2 | flow_interval_mean | +0.05999 ± 0.00350 | 0.1573 |
| cic_to_unsw | 5_core | LightGBM | 3 | flow_size_mean | +0.03077 ± 0.00227 | 0.1664 |
| cic_to_unsw | 5_core | LightGBM | 4 | flow_packet_count | +0.01610 ± 0.00276 | 0.0771 |
| cic_to_unsw | 5_core | LightGBM | 5 | flow_bytes | -0.05687 ± 0.00382 | 0.1194 |
| cic_to_unsw | 5_core | MLP | 1 | flow_size_mean | +0.15642 ± 0.00706 | — |
| cic_to_unsw | 5_core | MLP | 2 | flow_packet_count | +0.09180 ± 0.00184 | — |
| cic_to_unsw | 5_core | MLP | 3 | flow_interval_mean | +0.06029 ± 0.00096 | — |
| cic_to_unsw | 5_core | MLP | 4 | flow_bytes | +0.01032 ± 0.00172 | — |
| cic_to_unsw | 5_core | MLP | 5 | flow_duration | -0.00003 ± 0.00035 | — |
| cic_to_unsw | 11_si | XGBoost | 1 | flow_duration | +0.12797 ± 0.01001 | 0.0026 |
| cic_to_unsw | 11_si | XGBoost | 2 | flow_size_var | +0.00000 ± 0.00000 | 0.0005 |
| cic_to_unsw | 11_si | XGBoost | 3 | flow_interval_var | +0.00000 ± 0.00000 | 0.0008 |
| cic_to_unsw | 11_si | XGBoost | 4 | flow_packet_count | +0.00000 ± 0.00000 | 0.0007 |
| cic_to_unsw | 11_si | XGBoost | 5 | flow_fin_ratio | +0.00000 ± 0.00000 | 0.0009 |
| cic_to_unsw | 11_si | LightGBM | 1 | flow_duration | +0.07036 ± 0.00342 | 0.3297 |
| cic_to_unsw | 11_si | LightGBM | 2 | flow_size_mean | +0.00830 ± 0.00210 | 0.0516 |
| cic_to_unsw | 11_si | LightGBM | 3 | flow_bytes | +0.00104 ± 0.00093 | 0.0827 |
| cic_to_unsw | 11_si | LightGBM | 4 | flow_ack_ratio | +0.00000 ± 0.00000 | 0.0143 |
| cic_to_unsw | 11_si | LightGBM | 5 | flow_size_var | +0.00000 ± 0.00000 | 0.0926 |
| cic_to_unsw | 11_si | MLP | 1 | flow_size_mean | +0.15326 ± 0.00738 | — |
| cic_to_unsw | 11_si | MLP | 2 | flow_packet_count | +0.09519 ± 0.00197 | — |
| cic_to_unsw | 11_si | MLP | 3 | flow_interval_mean | +0.03091 ± 0.00094 | — |
| cic_to_unsw | 11_si | MLP | 4 | flow_bytes | +0.00317 ± 0.00228 | — |
| cic_to_unsw | 11_si | MLP | 5 | flow_duration | +0.00197 ± 0.00070 | — |
| time_wise | 5_core | XGBoost | 1 | flow_size_mean | +0.09157 ± 0.00232 | 0.0523 |
| time_wise | 5_core | XGBoost | 2 | flow_bytes | +0.02561 ± 0.00101 | 0.0482 |
| time_wise | 5_core | XGBoost | 3 | flow_interval_mean | +0.01875 ± 0.00033 | 0.0182 |
| time_wise | 5_core | XGBoost | 4 | flow_packet_count | +0.00027 ± 0.00030 | 0.0280 |
| time_wise | 5_core | XGBoost | 5 | flow_duration | -0.00046 ± 0.00034 | 0.8533 |
| time_wise | 5_core | LightGBM | 1 | flow_size_mean | +0.08072 ± 0.00157 | 0.1687 |
| time_wise | 5_core | LightGBM | 2 | flow_bytes | +0.02209 ± 0.00079 | 0.1473 |
| time_wise | 5_core | LightGBM | 3 | flow_interval_mean | +0.02097 ± 0.00084 | 0.2351 |
| time_wise | 5_core | LightGBM | 4 | flow_duration | +0.00001 ± 0.00035 | 0.2935 |
| time_wise | 5_core | LightGBM | 5 | flow_packet_count | -0.00010 ± 0.00028 | 0.1554 |
| time_wise | 5_core | MLP | 1 | flow_size_mean | +0.36258 ± 0.00488 | — |
| time_wise | 5_core | MLP | 2 | flow_interval_mean | +0.10239 ± 0.00331 | — |
| time_wise | 5_core | MLP | 3 | flow_duration | +0.00147 ± 0.00044 | — |
| time_wise | 5_core | MLP | 4 | flow_packet_count | -0.00026 ± 0.00035 | — |
| time_wise | 5_core | MLP | 5 | flow_bytes | -0.00056 ± 0.00034 | — |
| time_wise | 11_si | XGBoost | 1 | flow_syn_ratio | +0.11224 ± 0.00282 | 0.8167 |
| time_wise | 11_si | XGBoost | 2 | flow_interval_mean | +0.01864 ± 0.00045 | 0.0063 |
| time_wise | 11_si | XGBoost | 3 | flow_size_var | +0.00148 ± 0.00012 | 0.0068 |
| time_wise | 11_si | XGBoost | 4 | flow_size_mean | +0.00087 ± 0.00022 | 0.0082 |
| time_wise | 11_si | XGBoost | 5 | flow_rst_ratio | +0.00031 ± 0.00007 | 0.1089 |
| time_wise | 11_si | LightGBM | 1 | flow_syn_ratio | +0.10419 ± 0.00227 | 0.1042 |
| time_wise | 11_si | LightGBM | 2 | flow_interval_mean | +0.01217 ± 0.00007 | 0.1606 |
| time_wise | 11_si | LightGBM | 3 | flow_size_var | +0.00107 ± 0.00013 | 0.0729 |
| time_wise | 11_si | LightGBM | 4 | flow_size_mean | +0.00054 ± 0.00013 | 0.0629 |
| time_wise | 11_si | LightGBM | 5 | flow_bytes | +0.00029 ± 0.00016 | 0.1033 |
| time_wise | 11_si | MLP | 1 | flow_rst_ratio | +0.13539 ± 0.00193 | — |
| time_wise | 11_si | MLP | 2 | flow_size_mean | +0.00343 ± 0.00056 | — |
| time_wise | 11_si | MLP | 3 | flow_interval_var | +0.00199 ± 0.00175 | — |
| time_wise | 11_si | MLP | 4 | flow_syn_ratio | +0.00089 ± 0.00034 | — |
| time_wise | 11_si | MLP | 5 | flow_fin_ratio | +0.00044 ± 0.00019 | — |
| host_wise | 5_core | XGBoost | 1 | flow_size_mean | +0.26647 ± 0.00923 | 0.4823 |
| host_wise | 5_core | XGBoost | 2 | flow_bytes | +0.18515 ± 0.00626 | 0.3727 |
| host_wise | 5_core | XGBoost | 3 | flow_duration | +0.03198 ± 0.00126 | 0.0727 |
| host_wise | 5_core | XGBoost | 4 | flow_packet_count | +0.01229 ± 0.00131 | 0.0560 |
| host_wise | 5_core | XGBoost | 5 | flow_interval_mean | +0.00072 ± 0.00037 | 0.0163 |
| host_wise | 5_core | LightGBM | 1 | flow_size_mean | +0.29387 ± 0.00866 | 0.2768 |
| host_wise | 5_core | LightGBM | 2 | flow_bytes | +0.17708 ± 0.00583 | 0.2768 |
| host_wise | 5_core | LightGBM | 3 | flow_duration | +0.03576 ± 0.00146 | 0.2589 |
| host_wise | 5_core | LightGBM | 4 | flow_packet_count | +0.00288 ± 0.00068 | 0.1063 |
| host_wise | 5_core | LightGBM | 5 | flow_interval_mean | +0.00125 ± 0.00026 | 0.0811 |
| host_wise | 5_core | MLP | 1 | flow_size_mean | +0.19555 ± 0.00749 | — |
| host_wise | 5_core | MLP | 2 | flow_interval_mean | +0.06484 ± 0.00259 | — |
| host_wise | 5_core | MLP | 3 | flow_duration | +0.01943 ± 0.00298 | — |
| host_wise | 5_core | MLP | 4 | flow_bytes | -0.00035 ± 0.00177 | — |
| host_wise | 5_core | MLP | 5 | flow_packet_count | -0.01955 ± 0.00254 | — |
| host_wise | 11_si | XGBoost | 1 | flow_size_mean | +0.26647 ± 0.00923 | 0.4823 |
| host_wise | 11_si | XGBoost | 2 | flow_bytes | +0.18515 ± 0.00626 | 0.3727 |
| host_wise | 11_si | XGBoost | 3 | flow_duration | +0.03198 ± 0.00126 | 0.0727 |
| host_wise | 11_si | XGBoost | 4 | flow_packet_count | +0.01229 ± 0.00131 | 0.0560 |
| host_wise | 11_si | XGBoost | 5 | flow_interval_mean | +0.00072 ± 0.00037 | 0.0163 |
| host_wise | 11_si | LightGBM | 1 | flow_size_mean | +0.29387 ± 0.00866 | 0.2768 |
| host_wise | 11_si | LightGBM | 2 | flow_bytes | +0.17708 ± 0.00583 | 0.2768 |
| host_wise | 11_si | LightGBM | 3 | flow_duration | +0.03576 ± 0.00146 | 0.2589 |
| host_wise | 11_si | LightGBM | 4 | flow_packet_count | +0.00288 ± 0.00068 | 0.1063 |
| host_wise | 11_si | LightGBM | 5 | flow_interval_mean | +0.00125 ± 0.00026 | 0.0811 |
| host_wise | 11_si | MLP | 1 | flow_interval_mean | +0.02612 ± 0.00164 | — |
| host_wise | 11_si | MLP | 2 | flow_interval_var | +0.00000 ± 0.00000 | — |
| host_wise | 11_si | MLP | 3 | flow_size_var | +0.00000 ± 0.00000 | — |
| host_wise | 11_si | MLP | 4 | flow_fin_ratio | +0.00000 ± 0.00000 | — |
| host_wise | 11_si | MLP | 5 | flow_rst_ratio | +0.00000 ± 0.00000 | — |
