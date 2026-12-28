#!/usr/bin/env python3
import argparse
import concurrent.futures
import heapq
import json
import os
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

OUT_DIR = ROOT / "data" / "mapped" / "v12_widened"
ZEEK_IMAGE = "zeek/zeek:7.0.5"
ZEEK_SCRIPT = ROOT / "scripts" / "v12_zeek_flags.zeek"

FEATURES_5_CORE = [
    "flow_duration",
    "flow_packet_count",
    "flow_bytes",
    "flow_size_mean",
    "flow_interval_mean",
]

FEATURES_WIDENED = FEATURES_5_CORE + [
    "fwd_pkt_ratio",
    "bwd_pkt_ratio",
    "fwd_byte_ratio",
    "bwd_byte_ratio",
    "fin_cnt",
    "syn_cnt",
    "rst_cnt",
    "ack_cnt",
    "fin_ratio",
    "syn_ratio",
    "rst_ratio",
    "ack_ratio",
]


def canon_key(sip: str, sp: int, dip: str, dp: int, proto: int):
    a = (str(sip), int(sp))
    b = (str(dip), int(dp))
    return (a, b, int(proto)) if a <= b else (b, a, int(proto))


def _add_ratios(df: pd.DataFrame) -> pd.DataFrame:
    if len(df) == 0:
        return df
    tp = np.maximum(df["flow_packet_count"].to_numpy(dtype=np.float64), 1.0)
    tb = df["flow_bytes"].to_numpy(dtype=np.float64)
    tb_safe = np.where(tb > 0, tb, 1.0)
    df = df.copy()
    df["fwd_pkt_ratio"] = df["fwd_pkts"].to_numpy(dtype=np.float64) / tp
    df["bwd_pkt_ratio"] = df["bwd_pkts"].to_numpy(dtype=np.float64) / tp
    df["fwd_byte_ratio"] = np.where(tb > 0, df["fwd_bytes"].to_numpy(dtype=np.float64) / tb_safe, 0.0)
    df["bwd_byte_ratio"] = np.where(tb > 0, df["bwd_bytes"].to_numpy(dtype=np.float64) / tb_safe, 0.0)
    for f in ("fin", "syn", "rst", "ack"):
        df[f"{f}_ratio"] = df[f"{f}_cnt"].to_numpy(dtype=np.float64) / tp
    return df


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


def load_cic17_friday_labels(zip_path: Path) -> dict:
    raw_map: dict = {}
    with zipfile.ZipFile(zip_path) as z:
        fridays = [n for n in z.namelist() if "Friday" in n and n.endswith(".csv")]
        for fn in sorted(fridays):
            with z.open(fn) as rf:
                df = pd.read_csv(rf, encoding="latin1", low_memory=False)
            df.columns = [c.strip() for c in df.columns]
            if not all(k in df.columns for k in ("Source IP", "Source Port", "Destination IP", "Destination Port", "Protocol", "Label")):
                continue
            lbl_s = df["Label"].astype(str).str.strip().str.upper()
            mask = lbl_s.isin(["BENIGN", "PORTSCAN", "DDOS"])
            sub = df.loc[mask]
            for sip, sp, dip, dp, pr, lb in zip(
                sub["Source IP"], sub["Source Port"], sub["Destination IP"],
                sub["Destination Port"], sub["Protocol"], sub["Label"],
            ):
                try:
                    pr_i = int(float(pr))
                    if pr_i not in (6, 17):
                        continue
                    sp_i, dp_i = int(float(sp)), int(float(dp))
                except (ValueError, TypeError):
                    continue
                y = 0 if str(lb).strip().upper() == "BENIGN" else 1
                k = canon_key(str(sip).strip(), sp_i, str(dip).strip(), dp_i, pr_i)
                s = raw_map.get(k)
                if s is None:
                    raw_map[k] = {y}
                else:
                    s.add(y)
    return {k: next(iter(v)) for k, v in raw_map.items() if len(v) == 1}


def run_zeek_widened(pcap_path: Path, capture_id: str) -> tuple[pd.DataFrame, pd.DataFrame, float]:
    t0 = time.time()
    pcap_path = pcap_path.resolve()
    with tempfile.TemporaryDirectory(prefix="v12_zeek_") as td:
        cmd = [
            "docker", "run", "--rm",
            "-v", f"{pcap_path.parent}:/pcaps:ro",
            "-v", f"{ZEEK_SCRIPT.parent}:/scripts:ro",
            "-v", f"{td}:/out",
            ZEEK_IMAGE,
            "bash", "-c", f"cd /out && zeek -C -r /pcaps/{pcap_path.name} /scripts/{ZEEK_SCRIPT.name}",
        ]
        subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        conn_log = Path(td) / "conn.log"
        rows_ip, rows_pay = [], []
        if conn_log.exists():
            fields = None
            idx = {}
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
                    fin = 0 if p[idx["fin_cnt"]] == "-" else int(p[idx["fin_cnt"]])
                    syn = 0 if p[idx["syn_cnt"]] == "-" else int(p[idx["syn_cnt"]])
                    rst = 0 if p[idx["rst_cnt"]] == "-" else int(p[idx["rst_cnt"]])
                    ack = 0 if p[idx["ack_cnt"]] == "-" else int(p[idx["ack_cnt"]])
                    bip = float(oip + rip)
                    bpay = float(oby + rby)
                    base = {
                        "src_ip": p[idx["id.orig_h"]], "src_port": sp,
                        "dst_ip": p[idx["id.resp_h"]], "dst_port": dp,
                        "proto": proto, "ts_start": ts, "capture_id": capture_id,
                        "flow_duration": dur, "flow_packet_count": float(pkts),
                        "flow_interval_mean": dur / pkts,
                        "fwd_pkts": float(op), "bwd_pkts": float(rp),
                        "fin_cnt": float(fin), "syn_cnt": float(syn),
                        "rst_cnt": float(rst), "ack_cnt": float(ack),
                    }
                    rows_ip.append({**base, "flow_bytes": bip, "flow_size_mean": bip / pkts, "fwd_bytes": float(oip), "bwd_bytes": float(rip)})
                    rows_pay.append({**base, "flow_bytes": bpay, "flow_size_mean": bpay / pkts, "fwd_bytes": float(oby), "bwd_bytes": float(rby)})
    dt = time.time() - t0
    return _add_ratios(pd.DataFrame(rows_ip)), _add_ratios(pd.DataFrame(rows_pay)), dt


def run_nfstream_widened(pcap_path: Path, capture_id: str, accounting_mode: int) -> tuple[pd.DataFrame, float]:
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
    raw = raw[raw["bidirectional_packets"].astype(float) > 0].copy()
    pkts = raw["bidirectional_packets"].astype(float).to_numpy()
    fbytes = raw["bidirectional_bytes"].astype(float).to_numpy()
    dur = raw["bidirectional_duration_ms"].astype(float).to_numpy() / 1000.0
    iat = raw["bidirectional_mean_piat_ms"].astype(float).to_numpy() / 1000.0
    df = pd.DataFrame({
        "src_ip": raw["src_ip"].astype(str).to_numpy(),
        "src_port": raw["src_port"].astype(int).to_numpy(),
        "dst_ip": raw["dst_ip"].astype(str).to_numpy(),
        "dst_port": raw["dst_port"].astype(int).to_numpy(),
        "proto": raw["protocol"].astype(int).to_numpy(),
        "ts_start": raw["bidirectional_first_seen_ms"].astype(float).to_numpy() / 1000.0,
        "capture_id": capture_id,
        "flow_duration": dur,
        "flow_packet_count": pkts,
        "flow_bytes": fbytes,
        "flow_size_mean": fbytes / pkts,
        "flow_interval_mean": iat,
        "fwd_pkts": raw["src2dst_packets"].astype(float).to_numpy(),
        "bwd_pkts": raw["dst2src_packets"].astype(float).to_numpy(),
        "fwd_bytes": raw["src2dst_bytes"].astype(float).to_numpy(),
        "bwd_bytes": raw["dst2src_bytes"].astype(float).to_numpy(),
        "fin_cnt": raw["bidirectional_fin_packets"].astype(float).to_numpy(),
        "syn_cnt": raw["bidirectional_syn_packets"].astype(float).to_numpy(),
        "rst_cnt": raw["bidirectional_rst_packets"].astype(float).to_numpy(),
        "ack_cnt": raw["bidirectional_ack_packets"].astype(float).to_numpy(),
    })
    return _add_ratios(df), dt


def run_cfm_widened_worker(args_tuple):
    pcap_str, capture_id, max_pkts = args_tuple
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
    n_seen = 0
    try:
        session = FlowSession(output_mode="csv", output=tmp_name)
        session.output_writer = MemWriter()
        idle_heap = []
        long_set = set()
        orig_gc = session.garbage_collect

        class TrackedDict(dict):
            def __setitem__(self, k, v):
                v._v12_key = k
                super().__setitem__(k, v)
                heapq.heappush(idle_heap, (v.latest_timestamp, k))
                if v.duration >= 90:
                    long_set.add(k)

        session.flows = TrackedDict()

        def wrap_add(self, packet, direction):
            orig_add(self, packet, direction)
            k = getattr(self, "_v12_key", None)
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
                if max_pkts and n_seen >= max_pkts:
                    break
                n_seen += 1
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
        fp = float(r["tot_fwd_pkts"])
        bp = float(r["tot_bwd_pkts"])
        pkts = fp + bp
        if pkts <= 0:
            continue
        fb = float(r["totlen_fwd_pkts"])
        bb = float(r["totlen_bwd_pkts"])
        fbytes = fb + bb
        out_rows.append({
            "src_ip": str(r["src_ip"]), "src_port": int(r["src_port"]),
            "dst_ip": str(r["dst_ip"]), "dst_port": int(r["dst_port"]),
            "proto": proto, "ts_start": float(r["_ts_start"]), "capture_id": capture_id,
            "flow_duration": float(r["flow_duration"]),
            "flow_packet_count": pkts,
            "flow_bytes": fbytes,
            "flow_size_mean": fbytes / pkts,
            "flow_interval_mean": float(r["flow_iat_mean"]),
            "fwd_pkts": fp, "bwd_pkts": bp, "fwd_bytes": fb, "bwd_bytes": bb,
            "fin_cnt": float(r["fin_flag_cnt"]), "syn_cnt": float(r["syn_flag_cnt"]),
            "rst_cnt": float(r["rst_flag_cnt"]), "ack_cnt": float(r["ack_flag_cnt"]),
        })
    return capture_id, _add_ratios(pd.DataFrame(out_rows)), dt, hits["empty_fwd"]


def attach_labels(df: pd.DataFrame, fixed_y, lmap) -> pd.DataFrame:
    if len(df) == 0:
        return df
    if fixed_y is not None:
        out = df.copy()
        out["label"] = int(fixed_y)
        return out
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
    out = df.copy()
    out["label"] = [lmap.get(k, -1) for k in keys]
    return out[out["label"].isin([0, 1])].reset_index(drop=True)


def slice_pcap_libpcap(src: Path, dst: Path, max_packets: int) -> int:
    import struct
    if dst.exists() and dst.stat().st_size > 24:
        return max_packets
    n = 0
    with open(src, "rb") as rf, open(dst, "wb") as wf:
        ghdr = rf.read(24)
        if len(ghdr) < 24:
            return 0
        magic = ghdr[:4]
        endian = "<" if magic in (b"\xd4\xc3\xb2\xa1", b"\x4d\x3c\xb2\xa1") else ">"
        wf.write(ghdr)
        while n < max_packets:
            phdr = rf.read(16)
            if len(phdr) < 16:
                break
            _, _, incl_len, _ = struct.unpack(endian + "IIII", phdr)
            pkt = rf.read(incl_len)
            if len(pkt) < incl_len:
                break
            wf.write(phdr)
            wf.write(pkt)
            n += 1
    return n


def get_lab_caps(lab: str):
    if lab == "lab1_ctu_iot23":
        caps = []
        for c in ("CTU-IoT-Malware-Capture-1-1", "CTU-IoT-Malware-Capture-3-1"):
            d = ROOT / "data" / "external" / "iot23" / c
            caps.append((c, d / "capture.pcap", None, load_iot23_labels(d / "conn.log.labeled"), None))
        return caps
    if lab == "lab2_farmflow":
        b = ROOT / "data" / "external" / "farmflow" / "originals"
        return [
            ("08_2022_Normal", b / "08_2022_Normal.pcap", 0, None, None),
            ("08_2022_PortScan", b / "08_2022_PortScan.pcap", 1, None, None),
            ("09_2022_Normal", b / "09_2022_Normal.pcap", 0, None, None),
            ("09_2022_PortScan", b / "09_2022_PortScan.pcap", 1, None, None),
        ]
    if lab == "lab3_dapt2020_asu":
        b = ROOT / "data" / "external" / "dapt2020"
        return [
            ("day1_edge_benign", b / "day1_edge.pcap", 0, None, None),
            ("day2_edge_recon", b / "day2_edge.pcap", None, "dapt2020_day2_rule", None),
        ]
    if lab == "lab4_cic_iot_2023":
        b = ROOT / "data" / "external" / "cic_iot_2023"
        slices = b / "slices"
        slices.mkdir(parents=True, exist_ok=True)
        for src_name, ncap in [
            ("Recon-PortScan.pcap", 250000),
            ("Recon-OSScan.pcap", 250000),
            ("BenignTraffic3.pcap", 400000),
        ]:
            slice_pcap_libpcap(b / src_name, slices / src_name, ncap)
        return [
            ("Recon-PortScan", slices / "Recon-PortScan.pcap", 1, None, None),
            ("Recon-OSScan", slices / "Recon-OSScan.pcap", 1, None, None),
            ("BenignTraffic3", slices / "BenignTraffic3.pcap", 0, None, None),
        ]
    if lab == "lab5_cic_ids_2017":
        b = ROOT / "data" / "external" / "cicids2017"
        lmap = load_cic17_friday_labels(b / "GeneratedLabelledFlows.zip")
        return [("Friday_WorkingHours", b / "Friday-WorkingHours.pcap", None, lmap, None)]
    raise ValueError(lab)


def extract_lab(lab: str, workers: int = 4, skip_cfm: bool = False):
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    print(f"\n=== V12 Widened Extraction: {lab} ===")
    caps = get_lab_caps(lab)
    zip_l, zpay_l, nff_l, nfi_l = [], [], [], []
    zt = nfft = nfit = 0.0
    for cid, pcap, fy, lmap, _ in caps:
        print(f"  [{cid}] Zeek 7.0.5 (with exact TCP flags)...")
        zip_df, zpay_df, dtz = run_zeek_widened(pcap, cid)
        zt += dtz
        zip_df = attach_labels(zip_df, fy, lmap)
        zpay_df = attach_labels(zpay_df, fy, lmap)
        zip_l.append(zip_df)
        zpay_l.append(zpay_df)
        print(f"    Zeek: {len(zip_df):,} flows ({dtz:.1f}s)")

        print(f"  [{cid}] NFStream 6.6.0 (frame + IP)...")
        nff_df, dtf = run_nfstream_widened(pcap, cid, accounting_mode=0)
        nfi_df, dti = run_nfstream_widened(pcap, cid, accounting_mode=1)
        nfft += dtf; nfit += dti
        nff_l.append(attach_labels(nff_df, fy, lmap))
        nfi_l.append(attach_labels(nfi_df, fy, lmap))
        print(f"    NFStream: frame={len(nff_l[-1]):,} ({dtf:.1f}s), ip={len(nfi_l[-1]):,} ({dti:.1f}s)")

    for tname, parts in [
        ("zeek_7_0_5_ip", zip_l),
        ("zeek_7_0_5_payload", zpay_l),
        ("nfstream_6_6_0_frame", nff_l),
        ("nfstream_6_6_0_ip", nfi_l),
    ]:
        df = pd.concat(parts, ignore_index=True)
        p = OUT_DIR / f"{lab}__{tname}.parquet"
        df.to_parquet(p, index=False)
        vc = df["label"].value_counts().to_dict() if len(df) else {}
        print(f"  SAVED {p.name}: n={len(df):,} (0:{vc.get(0,0):,}, 1:{vc.get(1,0):,})")

    if not skip_cfm:
        print(f"  [{lab}] CICFlowMeter 0.5.0 (workers={min(workers, len(caps))})...")
        tasks = [(str(c[1]), c[0], c[4]) for c in caps]
        lookup = {c[0]: (c[2], c[3]) for c in caps}
        cfm_parts = []
        with concurrent.futures.ProcessPoolExecutor(max_workers=min(workers, len(caps))) as ex:
            for cid, cdf, dtc, hc in ex.map(run_cfm_widened_worker, tasks):
                fy, lmap = lookup[cid]
                cdf = attach_labels(cdf, fy, lmap)
                cfm_parts.append(cdf)
                print(f"    CFM [{cid}]: {len(cdf):,} flows ({dtc:.1f}s, empty_fwd={hc})")
        df = pd.concat(cfm_parts, ignore_index=True)
        p = OUT_DIR / f"{lab}__{'cicflowmeter_0_5_0'}.parquet"
        df.to_parquet(p, index=False)
        vc = df["label"].value_counts().to_dict() if len(df) else {}
        print(f"  SAVED {p.name}: n={len(df):,} (0:{vc.get(0,0):,}, 1:{vc.get(1,0):,})")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--labs", nargs="+", required=True)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--skip-cfm", action="store_true")
    args = ap.parse_args()
    for lab in args.labs:
        extract_lab(lab, workers=args.workers, skip_cfm=args.skip_cfm)


if __name__ == "__main__":
    main()
