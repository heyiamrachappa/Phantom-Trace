# Widened Common-Support Feature Set Specification (`exp4_widened_features_spec.md`)

**Total features:** `17` (`5` core + `4` directional ratios + `4` TCP flag counts + `4` TCP flag ratios).  
All 17 features are extracted natively and reproducibly from **Zeek `7.0.5`**, **NFStream `6.6.0`**, and **CICFlowMeter `0.5.0`** on identical raw PCAPs.

| # | Feature Name | Formula | Zeek `7.0.5` (+ `v12_zeek_flags.zeek`) | NFStream `6.6.0` | CICFlowMeter `0.5.0` |
|---:|---|---|---|---|---|
| 1 | `flow_duration` | seconds | `duration` (μs precision, `0` if `-`) | `bidirectional_duration_ms / 1000.0` *(integer-ms truncated)* | `flow_duration` (s) |
| 2 | `flow_packet_count` | `fwd_pkts + bwd_pkts` | `orig_pkts + resp_pkts` | `bidirectional_packets` | `tot_fwd_pkts + tot_bwd_pkts` *(+1 pkt-1 double-count bug)* |
| 3 | `flow_bytes` | `fwd_bytes + bwd_bytes` | IP: `orig_ip_bytes + resp_ip_bytes`; Payload: `orig_bytes + resp_bytes` | Frame (`mode=0`) / IP (`mode=1`): `bidirectional_bytes` | `totlen_fwd_pkts + totlen_bwd_pkts` *(L2 frame + pkt-1 bug)* |
| 4 | `flow_size_mean` | `flow_bytes / max(flow_packet_count, 1)` | derived | derived | derived |
| 5 | `flow_interval_mean` | mean inter-arrival (s) | `duration / flow_packet_count` | `bidirectional_mean_piat_ms / 1000.0` | `flow_iat_mean` |
| 6 | `fwd_pkt_ratio` | `fwd_pkts / max(flow_packet_count, 1)` | `orig_pkts / pkts` | `src2dst_packets / pkts` | `tot_fwd_pkts / pkts` |
| 7 | `bwd_pkt_ratio` | `bwd_pkts / max(flow_packet_count, 1)` | `resp_pkts / pkts` | `dst2src_packets / pkts` | `tot_bwd_pkts / pkts` |
| 8 | `fwd_byte_ratio` | `fwd_bytes / flow_bytes` (`0` if `flow_bytes == 0`) | `orig_{ip_,}bytes / bytes` | `src2dst_bytes / bytes` | `totlen_fwd_pkts / bytes` |
| 9 | `bwd_byte_ratio` | `bwd_bytes / flow_bytes` (`0` if `flow_bytes == 0`) | `resp_{ip_,}bytes / bytes` | `dst2src_bytes / bytes` | `totlen_bwd_pkts / bytes` |
| 10 | `fin_cnt` | packets with TCP `FIN` flag | `V12Flags::fin_cnt` (`tcp_packet` hook) | `bidirectional_fin_packets` | `fin_flag_cnt` |
| 11 | `syn_cnt` | packets with TCP `SYN` flag | `V12Flags::syn_cnt` (`tcp_packet` hook) | `bidirectional_syn_packets` | `syn_flag_cnt` |
| 12 | `rst_cnt` | packets with TCP `RST` flag | `V12Flags::rst_cnt` (`tcp_packet` hook) | `bidirectional_rst_packets` | `rst_flag_cnt` |
| 13 | `ack_cnt` | packets with TCP `ACK` flag | `V12Flags::ack_cnt` (`tcp_packet` hook) | `bidirectional_ack_packets` | `ack_flag_cnt` |
| 14 | `fin_ratio` | `fin_cnt / max(flow_packet_count, 1)` | derived | derived | derived |
| 15 | `syn_ratio` | `syn_cnt / max(flow_packet_count, 1)` | derived | derived | derived |
| 16 | `rst_ratio` | `rst_cnt / max(flow_packet_count, 1)` | derived | derived | derived |
| 17 | `ack_ratio` | `ack_cnt / max(flow_packet_count, 1)` | derived | derived | derived |

## Implementation Notes & Verified Alignment
- Default Zeek `conn.log` `history` only logs **first-seen** TCP flag characters rather than total packet counts. We attach [`scripts/v12_zeek_flags.zeek`](../../scripts/v12_zeek_flags.zeek) inside Docker `zeek/zeek:7.0.5` (`&priority=0` in `connection_state_remove`) to record exact per-flow TCP flag packet counts.
- Smoke verification on `08_2022_PortScan.pcap` confirms exact bit-for-bit agreement between Zeek `7.0.5` (+ script) and NFStream `6.6.0` (`accounting_mode=1`):
  - PortScan SYN (`42933 → 2607`): `fwd=1, bwd=0, fwd_B=44, bwd_B=0, FIN=0, SYN=1, RST=0, ACK=0`
  - Long MQTT (`51011 → 1883`): `fwd=561, bwd=561, fwd_B=36074, bwd_B=22474, FIN=0, SYN=0, RST=0, ACK=1122`
- Directional ratios use bounded `[0, 1]` fractions rather than `fwd / (bwd + ε)` to avoid singularities on unidirectional port-scan SYN probes where `bwd == 0`.
- For UDP flows, all 8 TCP flag features are identically `0.0` across all three tools.
