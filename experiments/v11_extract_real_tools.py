#!/usr/bin/env python3
import argparse
import concurrent.futures
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.pcap_extractors import ExtractorConfig, extract_flows_from_stream, flows_to_df

FEATURES_5_CORE = [
    "flow_duration",
    "flow_packet_count",
    "flow_bytes",
    "flow_size_mean",
    "flow_interval_mean",
]

OUT_PARQUET_DIR = ROOT / "data" / "mapped" / "v11_real_tools"
OUT_JSON_SUMMARY = ROOT / "results" / "v11" / "v11_real_tool_extraction_summary.json"
OUT_JSON_VALIDATOR = ROOT / "results" / "v11" / "v11_python_validator_check.json"

ZEEK_IMAGE = "zeek/zeek:7.0.5"


def canon_key(sip: str, sp: int, dip: str, dp: int, proto: int):
    a = (str(sip), int(sp))
    b = (str(dip), int(dp))
    return (a, b, int(proto)) if a <= b else (b, a, int(proto))


def load_iot23_labels(conn_path: Path) -> dict:
    raw_map: dict = {}
    with open(conn_path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            if not line or line.startswith("#"):
                continue
            parts = line.rstrip("\n").split("\t")
            if len(parts) < 21:
                continue
            tail = parts[20].split()
            if len(tail) < 2:
                continue
            if tail[1].lower() == "benign":
                y = 0
            elif len(tail) >= 3 and "portscan" in tail[2].lower():
                y = 1
            else:
                continue
            proto = 6 if parts[6] == "tcp" else (17 if parts[6] == "udp" else 0)
            if proto == 0:
                continue
            try:
                sp, dp = int(parts[3]), int(parts[5])
            except ValueError:
                continue
            k = canon_key(parts[2], sp, parts[4], dp, proto)
            s = raw_map.get(k)
            if s is None:
                raw_map[k] = {y}
            else:
                s.add(y)
    return {k: next(iter(v)) for k, v in raw_map.items() if len(v) == 1}


def build_kitsune_packet_label_map(pcap_path: Path, labels_csv: Path) -> dict:
    from src.pcap_extractors import iter_ipv4_packets

    lbl_df = pd.read_csv(labels_csv)
    labels = lbl_df[lbl_df.columns[-1]].to_numpy(dtype=np.int8)
    n_labels = len(labels)

    key_counts: dict = {}
    pkt_idx = 0
    ip_pkts = 0
    from scapy.utils import RawPcapNgReader
    import struct

    def _parse_eth_ipv4(buf: bytes):
        if len(buf) < 34:
            return None
        etype = struct.unpack_from("!H", buf, 12)[0]
        off = 14
        if etype == 0x8100 and len(buf) >= 38:
            etype = struct.unpack_from("!H", buf, 16)[0]
            off = 18
        if etype != 0x0800:
            return None
        ver_ihl = buf[off]
        ihl = (ver_ihl & 0x0F) * 4
        if (ver_ihl >> 4) != 4 or ihl < 20 or len(buf) < off + ihl:
            return None
        proto = buf[off + 9]
        if proto not in (6, 17):
            return None
        sip = ".".join(str(b) for b in buf[off + 12:off + 16])
        dip = ".".join(str(b) for b in buf[off + 16:off + 20])
        loff = off + ihl
        if len(buf) < loff + 4:
            return None
        sp, dp = struct.unpack_from("!HH", buf, loff)
        return canon_key(sip, sp, dip, dp, proto)

    reader = RawPcapNgReader(str(pcap_path))
    try:
        for pkt_data, meta in reader:
            if pkt_idx >= n_labels:
                pkt_idx += 1
                continue
            y = int(labels[pkt_idx])
            pkt_idx += 1
            k = _parse_eth_ipv4(pkt_data)
            if k is None:
                continue
            ip_pkts += 1
            c = key_counts.get(k)
            if c is None:
                key_counts[k] = [1 if y == 0 else 0, 1 if y == 1 else 0]
            else:
                c[y] += 1
    finally:
        reader.close()

    stats = {
        "total_packets_in_pcapng": pkt_idx,
        "total_labels_in_csv": n_labels,
        "exact_count_match": (pkt_idx == n_labels),
        "ipv4_tcp_udp_packets": ip_pkts,
        "unique_5tuples": len(key_counts),
        "pure_benign_5tuples": 0,
        "pure_attack_5tuples": 0,
        "mixed_ambiguous_5tuples": 0,
    }
    lmap = {}
    for k, (c0, c1) in key_counts.items():
        if c0 > 0 and c1 == 0:
            lmap[k] = 0
            stats["pure_benign_5tuples"] += 1
        elif c1 > 0 and c0 == 0:
            lmap[k] = 1
            stats["pure_attack_5tuples"] += 1
        else:
            stats["mixed_ambiguous_5tuples"] += 1
    return lmap, stats


def run_zeek_on_pcap(pcap_path: Path, capture_id: str) -> tuple[pd.DataFrame, pd.DataFrame, float]:
    t0 = time.time()
    pcap_path = pcap_path.resolve()
    with tempfile.TemporaryDirectory(prefix="v11_zeek_") as td:
        cmd = [
            "docker", "run", "--rm",
            "-v", f"{pcap_path.parent}:/pcaps:ro",
            "-v", f"{td}:/out",
            ZEEK_IMAGE,
            "bash", "-c", f"cd /out && zeek -C -r /pcaps/{pcap_path.name}",
        ]
        subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        conn_log = Path(td) / "conn.log"
        rows_ip = []
        rows_pay = []
        if conn_log.exists():
            fields = None
            with open(conn_log, "r", encoding="utf-8", errors="replace") as f:
                for line in f:
                    if line.startswith("#fields\t"):
                        fields = line.rstrip("\n").split("\t")[1:]
                        idx = {name: i for i, name in enumerate(fields)}
                        continue
                    if not line or line.startswith("#") or fields is None:
                        continue
                    p = line.rstrip("\n").split("\t")
                    if len(p) < len(fields):
                        continue
                    pr_str = p[idx["proto"]]
                    proto = 6 if pr_str == "tcp" else (17 if pr_str == "udp" else 0)
                    if proto == 0:
                        continue
                    try:
                        ts = float(p[idx["ts"]])
                        sp = int(p[idx["id.orig_p"]])
                        dp = int(p[idx["id.resp_p"]])
                    except ValueError:
                        continue
                    sip = p[idx["id.orig_h"]]
                    dip = p[idx["id.resp_h"]]
                    dur = 0.0 if p[idx["duration"]] == "-" else float(p[idx["duration"]])
                    op = 0 if p[idx["orig_pkts"]] == "-" else int(p[idx["orig_pkts"]])
                    rp = 0 if p[idx["resp_pkts"]] == "-" else int(p[idx["resp_pkts"]])
                    pkts = op + rp
                    if pkts <= 0:
                        continue
                    oip = 0 if p[idx["orig_ip_bytes"]] == "-" else int(p[idx["orig_ip_bytes"]])
                    rip = 0 if p[idx["resp_ip_bytes"]] == "-" else int(p[idx["resp_ip_bytes"]])
                    oby = 0 if p[idx["orig_bytes"]] == "-" else int(p[idx["orig_bytes"]])
                    rby = 0 if p[idx["resp_bytes"]] == "-" else int(p[idx["resp_bytes"]])
                    bip = float(oip + rip)
                    bpay = float(oby + rby)
                    iat = dur / pkts if pkts > 0 else 0.0
                    base = {
                        "src_ip": sip, "src_port": sp, "dst_ip": dip, "dst_port": dp,
                        "proto": proto, "ts_start": ts, "capture_id": capture_id,
                        "flow_duration": dur, "flow_packet_count": float(pkts),
                        "flow_interval_mean": iat,
                    }
                    rows_ip.append({**base, "flow_bytes": bip, "flow_size_mean": bip / pkts})
                    rows_pay.append({**base, "flow_bytes": bpay, "flow_size_mean": bpay / pkts})
    dt = time.time() - t0
    return pd.DataFrame(rows_ip), pd.DataFrame(rows_pay), dt


def run_nfstream_on_pcap(pcap_path: Path, capture_id: str, accounting_mode: int) -> tuple[pd.DataFrame, float]:
    from nfstream import NFStreamer

    t0 = time.time()
    raw = NFStreamer(
        source=str(pcap_path),
        statistical_analysis=True,
        accounting_mode=accounting_mode,
        n_dissections=0,
    ).to_pandas()
    dt = time.time() - t0
    if raw is None or len(raw) == 0:
        return pd.DataFrame(), dt
    raw = raw[raw["protocol"].isin([6, 17])].copy()
    pkts = raw["bidirectional_packets"].astype(float)
    raw = raw[pkts > 0].copy()
    pkts = raw["bidirectional_packets"].astype(float)
    fbytes = raw["bidirectional_bytes"].astype(float)
    dur = raw["bidirectional_duration_ms"].astype(float) / 1000.0
    iat = raw["bidirectional_mean_piat_ms"].astype(float) / 1000.0
    df = pd.DataFrame({
        "src_ip": raw["src_ip"].astype(str).values,
        "src_port": raw["src_port"].astype(int).values,
        "dst_ip": raw["dst_ip"].astype(str).values,
        "dst_port": raw["dst_port"].astype(int).values,
        "proto": raw["protocol"].astype(int).values,
        "ts_start": raw["bidirectional_first_seen_ms"].astype(float).values / 1000.0,
        "capture_id": capture_id,
        "flow_duration": dur.values,
        "flow_packet_count": pkts.values,
        "flow_bytes": fbytes.values,
        "flow_size_mean": (fbytes / pkts).values,
        "flow_interval_mean": iat.values,
    })
    return df, dt


def run_cfm_worker(args_tuple):
    pcap_str, capture_id = args_tuple
    from scapy.utils import PcapReader, PcapNgReader
    from cicflowmeter.flow_session import FlowSession
    from cicflowmeter.features.flow_bytes import FlowBytes
    from cicflowmeter.features.context import PacketDirection

    hits = {"empty_fwd": 0}

    def safe_min(self):
        vals = [self._header_size(p) for p, d in self.flow.packets if d == PacketDirection.FORWARD]
        if not vals:
            hits["empty_fwd"] += 1
            return 0
        return min(vals)

    FlowBytes.get_min_forward_header_bytes = safe_min

    rows = []

    class MemWriter:
        def write(self, data):
            rows.append(data)

    t0 = time.time()
    tmp_out = tempfile.NamedTemporaryFile(suffix=".csv", delete=False)
    tmp_name = tmp_out.name
    tmp_out.close()
    try:
        session = FlowSession(output_mode="csv", output=tmp_name)
        session.output_writer = MemWriter()
        reader_cls = PcapNgReader if pcap_str.endswith(".pcapng") else PcapReader
        with reader_cls(pcap_str) as pr:
            for pkt in pr:
                try:
                    session.process(pkt)
                except Exception:
                    continue
        session.flush_flows()
    finally:
        if os.path.exists(tmp_name):
            os.remove(tmp_name)
    dt = time.time() - t0
    out_rows = []
    for r in rows:
        proto = int(r.get("protocol", 0))
        if proto not in (6, 17):
            continue
        pkts = float(r["tot_fwd_pkts"] + r["tot_bwd_pkts"])
        if pkts <= 0:
            continue
        fbytes = float(r["totlen_fwd_pkts"] + r["totlen_bwd_pkts"])
        dur = float(r["flow_duration"])
        iat = float(r["flow_iat_mean"])
        out_rows.append({
            "src_ip": str(r["src_ip"]),
            "src_port": int(r["src_port"]),
            "dst_ip": str(r["dst_ip"]),
            "dst_port": int(r["dst_port"]),
            "proto": proto,
            "ts_start": 0.0,
            "capture_id": capture_id,
            "flow_duration": dur,
            "flow_packet_count": pkts,
            "flow_bytes": fbytes,
            "flow_size_mean": fbytes / pkts,
            "flow_interval_mean": iat,
        })
    return capture_id, pd.DataFrame(out_rows), dt, hits["empty_fwd"]


def run_cfm_ts_worker(args_tuple):
    import heapq
    pcap_str, capture_id = args_tuple
    from scapy.utils import PcapReader, PcapNgReader
    from cicflowmeter.constants import EXPIRED_UPDATE
    from cicflowmeter.flow_session import FlowSession
    from cicflowmeter.flow import Flow
    from cicflowmeter.features.flow_bytes import FlowBytes
    from cicflowmeter.features.context import PacketDirection

    hits = {"empty_fwd": 0}

    def safe_min(self):
        vals = [self._header_size(p) for p, d in self.flow.packets if d == PacketDirection.FORWARD]
        if not vals:
            hits["empty_fwd"] += 1
            return 0
        return min(vals)

    FlowBytes.get_min_forward_header_bytes = safe_min
    orig_get_data = Flow.get_data
    orig_add = Flow.add_packet

    def get_data_with_ts(self, include_fields=None):
        d = orig_get_data(self, include_fields)
        d["_ts_start"] = float(self.start_timestamp)
        return d

    Flow.get_data = get_data_with_ts

    rows = []

    class MemWriter:
        def write(self, data):
            rows.append(data)

    t0 = time.time()
    tmp_out = tempfile.NamedTemporaryFile(suffix=".csv", delete=False)
    tmp_name = tmp_out.name
    tmp_out.close()
    try:
        session = FlowSession(output_mode="csv", output=tmp_name)
        session.output_writer = MemWriter()
        idle_heap = []
        long_set = set()
        orig_gc = session.garbage_collect

        class TrackedDict(dict):
            def __setitem__(self, k, v):
                v._v11_key = k
                super().__setitem__(k, v)
                heapq.heappush(idle_heap, (v.latest_timestamp, k))
                if v.duration >= 90:
                    long_set.add(k)

        session.flows = TrackedDict()

        def wrap_add(self, packet, direction):
            orig_add(self, packet, direction)
            k = getattr(self, "_v11_key", None)
            if k is not None:
                heapq.heappush(idle_heap, (self.latest_timestamp, k))
                if self.duration >= 90:
                    long_set.add(k)

        Flow.add_packet = wrap_add

        def exact_heap_gc(latest_time):
            if latest_time is None:
                return orig_gc(None)
            while idle_heap and (latest_time - idle_heap[0][0]) >= EXPIRED_UPDATE:
                ts, k = heapq.heappop(idle_heap)
                f = session.flows.get(k)
                if f is not None and f.latest_timestamp == ts:
                    del session.flows[k]
                    long_set.discard(k)
                    session.output_writer.write(f.get_data(session.fields))
            for k in list(long_set):
                f = session.flows.get(k)
                if f is None:
                    long_set.discard(k)
                elif f.duration >= 90:
                    del session.flows[k]
                    long_set.discard(k)
                    session.output_writer.write(f.get_data(session.fields))

        session.garbage_collect = exact_heap_gc

        reader_cls = PcapNgReader if pcap_str.endswith(".pcapng") else PcapReader
        with reader_cls(pcap_str) as pr:
            for pkt in pr:
                try:
                    session.process(pkt)
                except Exception:
                    continue
        session.flush_flows()
    finally:
        Flow.add_packet = orig_add
        Flow.get_data = orig_get_data
        if os.path.exists(tmp_name):
            os.remove(tmp_name)
    dt = time.time() - t0
    out_rows = []
    for r in rows:
        proto = int(r.get("protocol", 0))
        if proto not in (6, 17):
            continue
        pkts = float(r["tot_fwd_pkts"] + r["tot_bwd_pkts"])
        if pkts <= 0:
            continue
        fbytes = float(r["totlen_fwd_pkts"] + r["totlen_bwd_pkts"])
        dur = float(r["flow_duration"])
        iat = float(r["flow_iat_mean"])
        out_rows.append({
            "src_ip": str(r["src_ip"]),
            "src_port": int(r["src_port"]),
            "dst_ip": str(r["dst_ip"]),
            "dst_port": int(r["dst_port"]),
            "proto": proto,
            "ts_start": float(r["_ts_start"]),
            "capture_id": capture_id,
            "flow_duration": dur,
            "flow_packet_count": pkts,
            "flow_bytes": fbytes,
            "flow_size_mean": fbytes / pkts,
            "flow_interval_mean": iat,
        })
    return capture_id, pd.DataFrame(out_rows), dt, hits["empty_fwd"]


def attach_labels_from_map(df: pd.DataFrame, lmap) -> pd.DataFrame:
    if len(df) == 0:
        return df
    if lmap == "dapt2020_day2_rule":
        atk_ips = {"184.98.36.245", "206.207.50.50"}
        amb_ips = {"209.147.138.38", "209.147.138.154"}
        ys = []
        for s, d in zip(df["src_ip"], df["dst_ip"]):
            if s in atk_ips or d in atk_ips:
                ys.append(1)
            elif s in amb_ips or d in amb_ips:
                ys.append(-1)
            elif s == "192.168.3.29" or d == "192.168.3.29":
                ys.append(0)
            else:
                ys.append(-1)
        out = df.copy()
        out["label"] = ys
        return out[out["label"].isin([0, 1])].reset_index(drop=True)
    keys = [
        canon_key(s, sp, d, dp, pr)
        for s, sp, d, dp, pr in zip(df["src_ip"], df["src_port"], df["dst_ip"], df["dst_port"], df["proto"])
    ]
    ys = [lmap.get(k, -1) for k in keys]
    out = df.copy()
    out["label"] = ys
    return out[out["label"].isin([0, 1])].reset_index(drop=True)


def get_lab_spec(lab: str):
    if lab == "lab1_ctu_iot23":
        caps = []
        for c in ("CTU-IoT-Malware-Capture-1-1", "CTU-IoT-Malware-Capture-3-1"):
            d = ROOT / "data" / "external" / "iot23" / c
            caps.append((c, d / "capture.pcap", None, load_iot23_labels(d / "conn.log.labeled")))
        return caps, None
    if lab == "lab2_farmflow":
        base = ROOT / "data" / "external" / "farmflow" / "originals"
        caps = [
            ("08_2022_Normal", base / "08_2022_Normal.pcap", 0, None),
            ("08_2022_PortScan", base / "08_2022_PortScan.pcap", 1, None),
            ("09_2022_Normal", base / "09_2022_Normal.pcap", 0, None),
            ("09_2022_PortScan", base / "09_2022_PortScan.pcap", 1, None),
        ]
        return caps, None
    if lab == "lab3_dapt2020_asu":
        base = ROOT / "data" / "external" / "dapt2020"
        d1 = base / "day1_edge.pcap"
        d2 = base / "day2_edge.pcap"
        if not d1.exists() or not d2.exists():
            raise FileNotFoundError(f"DAPT-2020 PCAPs missing in {base}")
        return [
            ("day1_edge_benign", d1, 0, None),
            ("day2_edge_recon", d2, None, "dapt2020_day2_rule"),
        ], {
            "attacker_ips": ["184.98.36.245", "206.207.50.50"],
            "benign_rule": "day1_edge.pcap (all Monday baseline) + day2_edge.pcap flows between 192.168.3.29 and non-attacker hosts (excluding ambiguous 209.147.138.*)",
            "evidence": "Zeek http.log on day2_edge.pcap confirms 206.207.50.50 (gobuster/3.0.1, Nikto/2.1.6, sqlmap/1.2.7) and 184.98.36.245 (Nmap Scripting Engine on ports 9000/9001/9002/80); neither appears on Monday day1_edge.pcap.",
        }
    if lab == "lab3_kitsune_bgu":
        base = ROOT / "data" / "external" / "kitsune"
        pcap = base / "OS_Scan_pcap.pcapng"
        lcsv = base / "OS_Scan_labels.csv"
        if not pcap.exists() or not lcsv.exists():
            raise FileNotFoundError(f"Kitsune OS Scan files missing in {base}")
        lmap, kstats = build_kitsune_packet_label_map(pcap, lcsv)
        return [("OS_Scan", pcap, None, lmap)], kstats
    raise ValueError(f"Unknown lab: {lab}")


def _validate_pair(df_py: pd.DataFrame, df_real: pd.DataFrame, label: str) -> dict:
    def _agg(df):
        d = df.copy()
        d["_ck"] = [
            canon_key(s, sp, t, dp, pr)
            for s, sp, t, dp, pr in zip(d["src_ip"], d["src_port"], d["dst_ip"], d["dst_port"], d["proto"])
        ]
        counts = d["_ck"].value_counts()
        uniq = counts[counts == 1].index
        return d[d["_ck"].isin(uniq)].set_index("_ck")

    a = _agg(df_py)
    b = _agg(df_real)
    common = a.index.intersection(b.index)
    res = {
        "pair": label,
        "python_unique_5tuples": int(len(a)),
        "real_unique_5tuples": int(len(b)),
        "matched_1to1_5tuples": int(len(common)),
        "features": {},
    }
    if len(common) < 10:
        return res
    aa = a.loc[common]
    bb = b.loc[common]
    for feat in FEATURES_5_CORE:
        va = aa[feat].to_numpy(dtype=float)
        vb = bb[feat].to_numpy(dtype=float)
        diff = np.abs(va - vb)
        denom = np.maximum(np.abs(vb), 1e-12)
        rel_ok = (diff <= 1e-3 * denom) | (diff <= 1e-6)
        rho = float(spearmanr(va, vb).statistic) if (np.std(va) > 0 and np.std(vb) > 0) else None
        res["features"][feat] = {
            "spearman_rho": None if (rho is None or np.isnan(rho)) else round(rho, 6),
            "exact_match_pct": round(float(rel_ok.mean() * 100.0), 3),
            "median_abs_err": float(np.median(diff)),
            "p95_abs_err": float(np.percentile(diff, 95)),
            "median_ratio_py_over_real": float(np.median((va + 1e-12) / (vb + 1e-12))),
        }
    return res


def extract_lab_all_tools(lab: str, run_cfm: bool = True, workers: int = 4) -> dict:
    OUT_PARQUET_DIR.mkdir(parents=True, exist_ok=True)
    print(f"\n=== Extracting {lab} with real pinned tools ===")
    caps, extra_stats = get_lab_spec(lab)
    summary = {"captures": [c[0] for c in caps], "tools": {}}
    if extra_stats is not None:
        summary["labeling_metadata"] = extra_stats
        print(f"  Labeling metadata: {json.dumps(extra_stats)}")

    zeek_ip_parts, zeek_pay_parts = [], []
    nf_frame_parts, nf_ip_parts = [], []
    zeek_t = nf_f_t = nf_i_t = 0.0

    for cid, pcap, fixed_y, lmap in caps:
        print(f"  [{cid}] Zeek 7.0.5...")
        zip_df, zpay_df, dtz = run_zeek_on_pcap(pcap, cid)
        zeek_t += dtz
        if fixed_y is not None:
            zip_df["label"] = fixed_y
            zpay_df["label"] = fixed_y
        else:
            zip_df = attach_labels_from_map(zip_df, lmap)
            zpay_df = attach_labels_from_map(zpay_df, lmap)
        zeek_ip_parts.append(zip_df)
        zeek_pay_parts.append(zpay_df)
        print(f"    Zeek 7.0.5: {len(zip_df):,} labeled flows in {dtz:.2f}s")

        print(f"  [{cid}] NFStream 6.6.0 (frame + IP)...")
        nff_df, dtnf = run_nfstream_on_pcap(pcap, cid, accounting_mode=0)
        nfi_df, dtni = run_nfstream_on_pcap(pcap, cid, accounting_mode=1)
        nf_f_t += dtnf
        nf_i_t += dtni
        if fixed_y is not None:
            nff_df["label"] = fixed_y
            nfi_df["label"] = fixed_y
        else:
            nff_df = attach_labels_from_map(nff_df, lmap)
            nfi_df = attach_labels_from_map(nfi_df, lmap)
        nf_frame_parts.append(nff_df)
        nf_ip_parts.append(nfi_df)
        print(f"    NFStream 6.6.0: frame={len(nff_df):,} ({dtnf:.2f}s), ip={len(nfi_df):,} ({dtni:.2f}s)")

    tool_dfs = {
        "zeek_7_0_5_ip": (pd.concat(zeek_ip_parts, ignore_index=True), zeek_t, 0),
        "zeek_7_0_5_payload": (pd.concat(zeek_pay_parts, ignore_index=True), zeek_t, 0),
        "nfstream_6_6_0_frame": (pd.concat(nf_frame_parts, ignore_index=True), nf_f_t, 0),
        "nfstream_6_6_0_ip": (pd.concat(nf_ip_parts, ignore_index=True), nf_i_t, 0),
    }

    for tname, (df, dt, hits) in tool_dfs.items():
        p = OUT_PARQUET_DIR / f"{lab}__{tname}.parquet"
        df.to_parquet(p, index=False)
        vc = df["label"].value_counts().to_dict() if len(df) else {}
        summary["tools"][tname] = {
            "parquet": str(p.relative_to(ROOT)),
            "n_flows": int(len(df)),
            "n_benign": int(vc.get(0, 0)),
            "n_attack": int(vc.get(1, 0)),
            "prevalence": round(float(df["label"].mean()), 5) if len(df) else 0.0,
            "n_unique_5core": int(len(df.drop_duplicates(subset=FEATURES_5_CORE))) if len(df) else 0,
            "runtime_s": round(dt, 2),
            "cfm_empty_fwd_bug_hits": int(hits),
        }
        print(
            f"  SAVED {tname}: n={len(df):,} (0:{vc.get(0,0):,}, 1:{vc.get(1,0):,}), "
            f"uniq_5core={summary['tools'][tname]['n_unique_5core']:,}"
        )

    if run_cfm:
        print(f"  [{lab}] CICFlowMeter 0.5.0 (exact heap GC, parallel workers={min(workers, len(caps))})...")
        cap_lookup = {c[0]: (c[2], c[3]) for c in caps}
        cfm_parts = []
        cfm_t = 0.0
        cfm_hits = 0
        tasks = [(str(c[1]), c[0]) for c in caps]
        with concurrent.futures.ProcessPoolExecutor(max_workers=min(workers, len(caps))) as ex:
            for cid, cdf, dtc, hitc in ex.map(run_cfm_ts_worker, tasks):
                cfm_t += dtc
                cfm_hits += hitc
                fixed_y, lmap = cap_lookup[cid]
                if fixed_y is not None:
                    cdf["label"] = fixed_y
                else:
                    cdf = attach_labels_from_map(cdf, lmap)
                cfm_parts.append(cdf)
                print(f"    CFM 0.5.0 [{cid}]: {len(cdf):,} labeled flows in {dtc:.2f}s (empty_fwd_hits={hitc})")
        tname = "cicflowmeter_0_5_0"
        df = pd.concat(cfm_parts, ignore_index=True)
        p = OUT_PARQUET_DIR / f"{lab}__{tname}.parquet"
        df.to_parquet(p, index=False)
        vc = df["label"].value_counts().to_dict() if len(df) else {}
        summary["tools"][tname] = {
            "parquet": str(p.relative_to(ROOT)),
            "n_flows": int(len(df)),
            "n_benign": int(vc.get(0, 0)),
            "n_attack": int(vc.get(1, 0)),
            "prevalence": round(float(df["label"].mean()), 5) if len(df) else 0.0,
            "n_unique_5core": int(len(df.drop_duplicates(subset=FEATURES_5_CORE))) if len(df) else 0,
            "runtime_s": round(cfm_t, 2),
            "cfm_empty_fwd_bug_hits": int(cfm_hits),
        }
        print(
            f"  SAVED {tname}: n={len(df):,} (0:{vc.get(0,0):,}, 1:{vc.get(1,0):,}), "
            f"uniq_5core={summary['tools'][tname]['n_unique_5core']:,}"
        )
    return summary


def validate_python_extractor_on_farmflow() -> dict:
    pcap = ROOT / "data" / "external" / "farmflow" / "originals" / "08_2022_PortScan.pcap"
    print(f"\n=== Validating src/pcap_extractors.py vs real tools on {pcap.name} ===")
    zip_df, zpay_df, _ = run_zeek_on_pcap(pcap, "val_ff")
    nff_df, _ = run_nfstream_on_pcap(pcap, "val_ff", accounting_mode=0)
    nfi_df, _ = run_nfstream_on_pcap(pcap, "val_ff", accounting_mode=1)
    _, cfm_df, _, cfm_hits = run_cfm_ts_worker((str(pcap), "val_ff"))

    cfg_zeek = ExtractorConfig("py_zeek_ip", byte_mode="ip", iat_mode="dur_over_pkts", idle_timeout_s=30.0, active_timeout_s=300.0, fin_split=False, dedup_syn_retransmit=True, direction_mode="bidir")
    cfg_nf_frame = ExtractorConfig("py_nf_frame", byte_mode="frame", iat_mode="exact", idle_timeout_s=120.0, active_timeout_s=1800.0, fin_split=False, dedup_syn_retransmit=False, direction_mode="bidir")
    cfg_nf_ip = ExtractorConfig("py_nf_ip", byte_mode="ip", iat_mode="exact", idle_timeout_s=120.0, active_timeout_s=1800.0, fin_split=False, dedup_syn_retransmit=False, direction_mode="bidir")
    cfg_cfm = ExtractorConfig("py_cfm_frame", byte_mode="frame", iat_mode="exact", idle_timeout_s=240.0, active_timeout_s=120.0, fin_split=True, dedup_syn_retransmit=False, direction_mode="bidir")
    cfg_pay = ExtractorConfig("py_zeek_pay", byte_mode="payload", iat_mode="dur_over_pkts", idle_timeout_s=30.0, active_timeout_s=300.0, fin_split=False, dedup_syn_retransmit=True, direction_mode="bidir")

    comparisons = []
    for cfg, real_df, lbl in [
        (cfg_zeek, zip_df, "python_vs_zeek_7_0_5_ip"),
        (cfg_pay, zpay_df, "python_vs_zeek_7_0_5_payload"),
        (cfg_nf_frame, nff_df, "python_vs_nfstream_6_6_0_frame"),
        (cfg_nf_ip, nfi_df, "python_vs_nfstream_6_6_0_ip"),
        (cfg_cfm, cfm_df, "python_vs_cicflowmeter_0_5_0_frame"),
    ]:
        with open(pcap, "rb") as fp:
            py_df = flows_to_df(extract_flows_from_stream(fp, cfg, label=1, capture_id="val_ff"))
        res = _validate_pair(py_df, real_df, lbl)
        comparisons.append(res)
        b_rho = res["features"].get("flow_bytes", {}).get("spearman_rho")
        b_ex = res["features"].get("flow_bytes", {}).get("exact_match_pct")
        i_rho = res["features"].get("flow_interval_mean", {}).get("spearman_rho")
        print(f"  {lbl}: matched={res['matched_1to1_5tuples']:,}, bytes_rho={b_rho} (exact={b_ex}%), iat_rho={i_rho}")

    cross_real = [
        _validate_pair(zip_df, nfi_df, "zeek_7_0_5_ip_vs_nfstream_6_6_0_ip"),
        _validate_pair(nff_df, cfm_df, "nfstream_6_6_0_frame_vs_cicflowmeter_0_5_0_frame"),
        _validate_pair(zip_df, nff_df, "zeek_7_0_5_ip_vs_nfstream_6_6_0_frame"),
    ]
    out = {
        "validation_pcap": str(pcap.relative_to(ROOT)),
        "cfm_empty_fwd_bug_hits": int(cfm_hits),
        "note": (
            "Empirically verified tool byte semantics: Zeek 7.0.5 conn.log provides both IP bytes "
            "(orig_ip_bytes+resp_ip_bytes) and L4 payload bytes (orig_bytes+resp_bytes); "
            "NFStream 6.6.0 default accounting_mode=0 outputs L2 frame bytes (accounting_mode=1 outputs IP bytes); "
            "Python cicflowmeter 0.5.0 outputs len(packet) L2 frame bytes (not L4 payload) and triggers an upstream "
            "ValueError in get_min_forward_header_bytes() on expired-reverse flows (handled via safe_min returning 0 "
            "for that unused header field only) and uses a wall-clock GC thread in AsyncSniffer offline mode "
            "(bypassed by calling FlowSession.process directly with PcapReader + flush_flows)."
        ),
        "python_vs_real_tools": comparisons,
        "real_tool_cross_checks": cross_real,
    }
    OUT_JSON_VALIDATOR.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_JSON_VALIDATOR, "w") as f:
        json.dump(out, f, indent=2)
    print(f"Saved validator report: {OUT_JSON_VALIDATOR}")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--labs", nargs="+", default=["lab1_ctu_iot23", "lab2_farmflow"])
    ap.add_argument("--skip-cfm", action="store_true")
    ap.add_argument("--validate", action="store_true")
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()

    OUT_JSON_SUMMARY.parent.mkdir(parents=True, exist_ok=True)
    existing = {}
    if OUT_JSON_SUMMARY.exists():
        with open(OUT_JSON_SUMMARY) as f:
            existing = json.load(f)
    labs_out = existing.get("labs", {})

    if args.validate:
        validate_python_extractor_on_farmflow()

    for lab in args.labs:
        labs_out[lab] = extract_lab_all_tools(lab, run_cfm=not args.skip_cfm, workers=args.workers)

    payload = {
        "protocol": "configs/v11_real_tools_protocol.yaml",
        "pinned_tools": {
            "zeek": "docker.io/zeek/zeek:7.0.5 (sha256:e91c03763aaa9f6ca5c9baaa1a868373c3e06422df8cd50977019c59b23905c3)",
            "nfstream": "6.6.0 (venv_tools)",
            "cicflowmeter": "0.5.0 (venv_tools; deterministic FlowSession without wall-clock GC thread; safe_min guard for upstream empty-forward ValueError)",
        },
        "labs": labs_out,
    }
    with open(OUT_JSON_SUMMARY, "w") as f:
        json.dump(payload, f, indent=2)
    print(f"\nSaved extraction summary: {OUT_JSON_SUMMARY}")


if __name__ == "__main__":
    main()
