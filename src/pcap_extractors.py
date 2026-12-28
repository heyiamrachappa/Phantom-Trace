"""Fast pure-Python libpcap flow extractor with single-variable exporter controls.

Supports libpcap (us & ns, little/big endian) over Ethernet (DLT 1), Raw IP (101/12),
Linux SLL (113), and Linux SLL2 (276). Extracts IPv4 TCP/UDP flows deterministically.
"""

from __future__ import annotations

import io
import socket
import struct
from dataclasses import dataclass
from typing import BinaryIO, Iterator

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class ExtractorConfig:
    name: str
    byte_mode: str = "ip"              # "ip" | "payload" | "frame"
    iat_mode: str = "exact"            # "exact" | "dur_over_pkts"
    idle_timeout_s: float = 120.0
    active_timeout_s: float = 120.0
    fin_split: bool = False
    dedup_syn_retransmit: bool = False
    direction_mode: str = "bidir"      # "bidir" | "unidir"
    dedup_flows: bool = False


def _parse_ipv4_packet(data: bytes, network: int, ts: float, origlen: int):
    caplen = len(data)
    if network == 1:
        if caplen < 14:
            return None
        eth_type = struct.unpack_from("!H", data, 12)[0]
        off = 14
        if eth_type == 0x8100 and caplen >= 18:
            eth_type = struct.unpack_from("!H", data, 16)[0]
            off = 18
        if eth_type != 0x0800:
            return None
    elif network == 113:
        if caplen < 16:
            return None
        eth_type = struct.unpack_from("!H", data, 14)[0]
        off = 16
        if eth_type != 0x0800:
            return None
    elif network == 276:
        if caplen < 20:
            return None
        eth_type = struct.unpack_from("!H", data, 0)[0]
        off = 20
        if eth_type != 0x0800:
            return None
    elif network in (101, 12, 228):
        off = 0
    else:
        return None

    if caplen < off + 20:
        return None
    ver_ihl = data[off]
    if (ver_ihl >> 4) != 4:
        return None
    ihl = (ver_ihl & 0x0F) * 4
    if ihl < 20 or caplen < off + ihl:
        return None
    ip_tot_len = struct.unpack_from("!H", data, off + 2)[0]
    proto = data[off + 9]
    if proto not in (6, 17):
        return None
    src_ip = socket.inet_ntoa(data[off + 12: off + 16])
    dst_ip = socket.inet_ntoa(data[off + 16: off + 20])
    l4_off = off + ihl
    tcp_flags = 0

    if proto == 6:
        if caplen < l4_off + 20:
            return None
        src_port, dst_port = struct.unpack_from("!HH", data, l4_off)
        tcp_hdr_len = ((data[l4_off + 12] >> 4) & 0x0F) * 4
        if tcp_hdr_len < 20:
            tcp_hdr_len = 20
        tcp_flags = data[l4_off + 13]
        payload_len = max(0, ip_tot_len - ihl - tcp_hdr_len)
    else:
        if caplen < l4_off + 8:
            return None
        src_port, dst_port = struct.unpack_from("!HH", data, l4_off)
        payload_len = max(0, ip_tot_len - ihl - 8)

    return (ts, src_ip, src_port, dst_ip, dst_port, proto, ip_tot_len, payload_len, origlen, tcp_flags)


def _iter_pcapng_packets(fp: BinaryIO, first8: bytes, max_packets: int | None = None):
    if len(first8) < 8:
        return
    bom = fp.read(4)
    if len(bom) < 4:
        return
    if bom == b"\x4d\x3c\x2b\x1a":
        endian = "<"
    elif bom == b"\x1a\x2b\x3c\x4d":
        endian = ">"
    else:
        return
    blk_len = struct.unpack(endian + "I", first8[4:8])[0]
    rem = max(0, blk_len - 12)
    if rem:
        fp.read(rem)

    interfaces: list[tuple[int, float]] = []
    count = 0
    while True:
        hdr = fp.read(8)
        if len(hdr) < 8:
            break
        btype, blen = struct.unpack(endian + "II", hdr)
        if blen < 12:
            break
        body = fp.read(blen - 12)
        trail = fp.read(4)
        if len(body) < blen - 12 or len(trail) < 4:
            break

        if btype == 0x0A0D0D0A:
            # New Section Header Block
            if len(body) >= 4:
                nbom = body[:4]
                if nbom == b"\x4d\x3c\x2b\x1a":
                    endian = "<"
                elif nbom == b"\x1a\x2b\x3c\x4d":
                    endian = ">"
            interfaces = []
        elif btype == 1:
            # Interface Description Block
            if len(body) >= 8:
                link_type = struct.unpack_from(endian + "H", body, 0)[0]
                ts_scale = 1e-6
                opt_off = 8
                while opt_off + 4 <= len(body):
                    ocode, olen = struct.unpack_from(endian + "HH", body, opt_off)
                    opt_off += 4
                    if ocode == 0:
                        break
                    if ocode == 9 and olen >= 1 and opt_off + 1 <= len(body):
                        v = body[opt_off]
                        if v & 0x80:
                            ts_scale = 2.0 ** (-(v & 0x7F))
                        else:
                            ts_scale = 10.0 ** (-v)
                    opt_off += (olen + 3) & ~3
                interfaces.append((link_type, ts_scale))
        elif btype == 6:
            # Enhanced Packet Block
            if len(body) < 20:
                continue
            if_id, ts_hi, ts_lo, caplen, origlen = struct.unpack_from(endian + "IIIII", body, 0)
            if if_id >= len(interfaces):
                continue
            link_type, ts_scale = interfaces[if_id]
            ts = ((ts_hi << 32) | ts_lo) * ts_scale
            pdata = body[20: 20 + caplen]
            pkt = _parse_ipv4_packet(pdata, link_type, ts, origlen)
            if pkt is not None:
                yield pkt
                count += 1
                if max_packets is not None and count >= max_packets:
                    break


def iter_ipv4_packets(fp: BinaryIO, max_packets: int | None = None) -> Iterator[tuple[float, str, int, str, int, int, int, int, int, int]]:
    """Yield (ts, src_ip, src_port, dst_ip, dst_port, proto, ip_len, payload_len, frame_len, tcp_flags)."""
    first8 = fp.read(8)
    if len(first8) < 8:
        return
    magic = first8[:4]
    if magic == b"\x0a\x0d\x0d\x0a":
        yield from _iter_pcapng_packets(fp, first8, max_packets=max_packets)
        return
    if magic == b"\xd4\xc3\xb2\xa1":
        endian, ts_scale = "<", 1e-6
    elif magic == b"\xa1\xb2\xc3\xd4":
        endian, ts_scale = ">", 1e-6
    elif magic == b"\x4d\x3c\xb2\xa1":
        endian, ts_scale = "<", 1e-9
    elif magic == b"\xa1\xb2\x3c\x4d":
        endian, ts_scale = ">", 1e-9
    else:
        return

    rest = fp.read(16)
    if len(rest) < 16:
        return
    ghdr = first8 + rest
    _, _, _, _, _, network = struct.unpack(endian + "HHIIII", ghdr[4:24])
    phdr_struct = struct.Struct(endian + "IIII")
    count = 0

    while True:
        phdr = fp.read(16)
        if len(phdr) < 16:
            break
        ts_sec, ts_sub, caplen, origlen = phdr_struct.unpack(phdr)
        data = fp.read(caplen)
        if len(data) < caplen:
            break
        ts = ts_sec + ts_sub * ts_scale
        pkt = _parse_ipv4_packet(data, network, ts, origlen)
        if pkt is not None:
            yield pkt
            count += 1
            if max_packets is not None and count >= max_packets:
                break


def _finalize_flow(st: list, cfg: ExtractorConfig, label: int | None, capture_id: str) -> dict:
    # st = [src_ip, src_port, dst_ip, dst_port, proto, ts_start, ts_last, pkts, bytes_tot, iat_sum, iat_cnt]
    dur = max(0.0, st[6] - st[5])
    pkts = st[7]
    btot = float(st[8])
    smean = btot / pkts if pkts > 0 else 0.0
    if cfg.iat_mode == "dur_over_pkts":
        iat = dur / pkts if pkts > 0 else 0.0
    else:
        iat = (st[9] / st[10]) if st[10] > 0 else 0.0
    row = {
        "src_ip": st[0],
        "src_port": st[1],
        "dst_ip": st[2],
        "dst_port": st[3],
        "proto": st[4],
        "ts_start": st[5],
        "flow_duration": dur,
        "flow_packet_count": float(pkts),
        "flow_bytes": btot,
        "flow_size_mean": smean,
        "flow_interval_mean": iat,
        "capture_id": capture_id,
    }
    if label is not None:
        row["label"] = int(label)
    return row


def extract_flows_from_stream(
    fp: BinaryIO,
    cfg: ExtractorConfig,
    label: int | None = None,
    capture_id: str = "",
    max_packets: int | None = None,
    max_flows: int | None = None,
) -> list[dict]:
    active: dict[tuple, list] = {}
    seen_syn: dict[tuple, bool] = {}
    finished: list[dict] = []

    for ts, sip, sp, dip, dp, proto, ip_len, pay_len, frm_len, flags in iter_ipv4_packets(fp, max_packets=max_packets):
        if cfg.direction_mode == "bidir":
            a = (sip, sp)
            b = (dip, dp)
            key = (a, b, proto) if a <= b else (b, a, proto)
        else:
            key = ((sip, sp), (dip, dp), proto)

        if cfg.byte_mode == "ip":
            blen = ip_len
        elif cfg.byte_mode == "payload":
            blen = pay_len
        else:
            blen = frm_len

        is_pure_syn = (proto == 6) and ((flags & 0x02) != 0) and ((flags & 0x10) == 0)
        is_fin = (proto == 6) and ((flags & 0x01) != 0)

        st = active.get(key)
        if st is not None:
            if (ts - st[6] > cfg.idle_timeout_s) or (ts - st[5] > cfg.active_timeout_s):
                finished.append(_finalize_flow(st, cfg, label, capture_id))
                del active[key]
                seen_syn.pop(key, None)
                st = None

        if st is None:
            active[key] = [sip, sp, dip, dp, proto, ts, ts, 1, blen, 0.0, 0]
            if is_pure_syn:
                seen_syn[key] = True
        else:
            if cfg.dedup_syn_retransmit and is_pure_syn and seen_syn.get(key, False):
                continue
            dt = max(0.0, ts - st[6])
            st[6] = max(st[6], ts)
            st[7] += 1
            st[8] += blen
            st[9] += dt
            st[10] += 1
            if is_pure_syn:
                seen_syn[key] = True

        if cfg.fin_split and is_fin and key in active:
            finished.append(_finalize_flow(active.pop(key), cfg, label, capture_id))
            seen_syn.pop(key, None)

        if max_flows is not None and len(finished) >= max_flows:
            break

    for st in active.values():
        if max_flows is not None and len(finished) >= max_flows:
            break
        finished.append(_finalize_flow(st, cfg, label, capture_id))

    if cfg.dedup_flows and finished:
        seen = set()
        deduped = []
        for r in finished:
            sig = (
                round(r["flow_duration"], 6),
                r["flow_packet_count"],
                r["flow_bytes"],
                round(r["flow_size_mean"], 6),
                round(r["flow_interval_mean"], 6),
            )
            if sig not in seen:
                seen.add(sig)
                deduped.append(r)
        return deduped
    return finished


def flows_to_df(rows: list[dict]) -> pd.DataFrame:
    if not rows:
        return pd.DataFrame(columns=[
            "src_ip", "src_port", "dst_ip", "dst_port", "proto", "ts_start",
            "flow_duration", "flow_packet_count", "flow_bytes",
            "flow_size_mean", "flow_interval_mean", "capture_id", "label",
        ])
    return pd.DataFrame(rows)
