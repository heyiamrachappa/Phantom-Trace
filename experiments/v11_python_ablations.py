#!/usr/bin/env python3
import json
import sys
import time
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.features import FEATURES_5_CORE
from src.metrics import compute_classification_metrics
from src.models import fit_unified_model, predict_unified
from src.pcap_extractors import ExtractorConfig, extract_flows_from_stream, flows_to_df
from experiments.v11_real_tools_study import build_splits_strict, _boot_ci

OUT_JSON = ROOT / "results" / "v11" / "v11_python_single_var_ablations.json"
CACHE_DIR = ROOT / "data" / "mapped" / "v11_py_ablations"
MODELS = ["random_forest", "xgboost"]
SEEDS = [42, 7, 13]

BASE = ExtractorConfig(
    name="base_zeek_ip",
    byte_mode="ip",
    iat_mode="dur_over_pkts",
    idle_timeout_s=30.0,
    active_timeout_s=300.0,
    fin_split=False,
    dedup_syn_retransmit=True,
    direction_mode="bidir",
    dedup_flows=False,
)

ABLATIONS = [
    ("byte_payload", replace(BASE, name="abl_byte_payload", byte_mode="payload")),
    ("byte_frame", replace(BASE, name="abl_byte_frame", byte_mode="frame")),
    ("idle_60s", replace(BASE, name="abl_idle_60s", idle_timeout_s=60.0)),
    ("idle_120s", replace(BASE, name="abl_idle_120s", idle_timeout_s=120.0)),
    ("dir_unidir", replace(BASE, name="abl_dir_unidir", direction_mode="unidir")),
    ("fin_split_true", replace(BASE, name="abl_fin_split_true", fin_split=True)),
    ("iat_exact", replace(BASE, name="abl_iat_exact", iat_mode="exact")),
    ("keep_syn_retx", replace(BASE, name="abl_keep_syn_retx", dedup_syn_retransmit=False)),
]


def _canon(s, sp, d, dp, pr):
    a, b = (str(s), int(sp)), (str(d), int(dp))
    return (a, b, int(pr)) if a <= b else (b, a, int(pr))


def _load_iot23_labels(conn_path: Path) -> dict:
    raw_map = {}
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
            k = _canon(parts[2], sp, parts[4], dp, proto)
            s = raw_map.get(k)
            if s is None:
                raw_map[k] = {y}
            else:
                s.add(y)
    return {k: next(iter(v)) for k, v in raw_map.items() if len(v) == 1}


def extract_lab_py(lab: str, cfg: ExtractorConfig) -> pd.DataFrame:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cp = CACHE_DIR / f"{lab}__{cfg.name}.parquet"
    if cp.exists():
        return pd.read_parquet(cp)
    rows = []
    if lab == "lab1_ctu_iot23":
        for cap in ("CTU-IoT-Malware-Capture-1-1", "CTU-IoT-Malware-Capture-3-1"):
            d = ROOT / "data" / "external" / "iot23" / cap
            lmap = _load_iot23_labels(d / "conn.log.labeled")
            with open(d / "capture.pcap", "rb") as fp:
                ext = extract_flows_from_stream(fp, cfg, label=None, capture_id=cap, max_packets=400000)
            for r in ext:
                y = lmap.get(_canon(r["src_ip"], r["src_port"], r["dst_ip"], r["dst_port"], r["proto"]))
                if y is not None:
                    r["label"] = y
                    rows.append(r)
    elif lab == "lab2_farmflow":
        base = ROOT / "data" / "external" / "farmflow" / "originals"
        for cid, fname, lbl in [
            ("08_2022_Normal", "08_2022_Normal.pcap", 0),
            ("08_2022_PortScan", "08_2022_PortScan.pcap", 1),
            ("09_2022_Normal", "09_2022_Normal.pcap", 0),
            ("09_2022_PortScan", "09_2022_PortScan.pcap", 1),
        ]:
            with open(base / fname, "rb") as fp:
                rows.extend(extract_flows_from_stream(fp, cfg, label=lbl, capture_id=cid, max_packets=400000))
    elif lab == "lab3_dapt2020_asu":
        base = ROOT / "data" / "external" / "dapt2020"
        atk_ips = {"184.98.36.245", "206.207.50.50"}
        amb_ips = {"209.147.138.38", "209.147.138.154"}
        with open(base / "day1_edge.pcap", "rb") as fp:
            rows.extend(extract_flows_from_stream(fp, cfg, label=0, capture_id="day1_edge"))
        with open(base / "day2_edge.pcap", "rb") as fp:
            ext = extract_flows_from_stream(fp, cfg, label=None, capture_id="day2_edge")
        for r in ext:
            s, d = r["src_ip"], r["dst_ip"]
            if s in atk_ips or d in atk_ips:
                r["label"] = 1
                rows.append(r)
            elif s in amb_ips or d in amb_ips:
                continue
            elif s == "192.168.3.29" or d == "192.168.3.29":
                r["label"] = 0
                rows.append(r)
    else:
        raise ValueError(lab)
    df = flows_to_df(rows)
    df.to_parquet(cp, index=False)
    print(f"  py {lab}__{cfg.name}: n={len(df):,} (prev={df['label'].mean():.3f})")
    return df


def _eval(tr, va, te):
    Xtr = tr[FEATURES_5_CORE].to_numpy(dtype=np.float64)
    ytr = tr["label"].to_numpy(dtype=int)
    Xva = va[FEATURES_5_CORE].to_numpy(dtype=np.float64)
    yva = va["label"].to_numpy(dtype=int)
    Xte = te[FEATURES_5_CORE].to_numpy(dtype=np.float64)
    yte = te["label"].to_numpy(dtype=int)
    mccs = []
    for m in MODELS:
        for s in SEEDS:
            clf, _ = fit_unified_model(m, Xtr, ytr, Xva, yva, seed=s)
            yp, ypr, raw = predict_unified(clf, m, Xte)
            mccs.append(compute_classification_metrics(yte, yp, ypr, raw_score=raw)["mcc"])
    return float(np.mean(mccs))


def main():
    t0 = time.time()
    labs = ["lab1_ctu_iot23", "lab2_farmflow", "lab3_dapt2020_asu"]
    all_cfgs = [("base_zeek_ip", BASE)] + ABLATIONS

    raw_dfs = {}
    for name, cfg in all_cfgs:
        for lab in labs:
            raw_dfs[(lab, name)] = extract_lab_py(lab, cfg)

    results = {}
    for mode in ("raw", "dedup"):
        dedup = (mode == "dedup")
        base_splits = {}
        for lab in labs:
            sp, _ = build_splits_strict(raw_dfs[(lab, "base_zeek_ip")], dedup=dedup, seed=42)
            base_splits[lab] = sp
        mode_res = {}
        for name, _ in ABLATIONS:
            same_lab_deltas, cross_lab_deltas = [], []
            pair_details = {}
            for lab in labs:
                sp_a, _ = build_splits_strict(raw_dfs[(lab, name)], dedup=dedup, seed=42)
                if sp_a is None or base_splits[lab] is None:
                    continue
                tr_b, va_b, te_b = base_splits[lab]
                tr_a, va_a, te_a = sp_a
                m_base_in = _eval(tr_b, va_b, te_b)
                m_b_to_a = _eval(tr_b, va_b, te_a)
                m_a_to_b = _eval(tr_a, va_a, te_b)
                d1 = m_b_to_a - m_base_in
                d2 = m_a_to_b - m_base_in
                same_lab_deltas.extend([d1, d2])
                pair_details[f"{lab}_same_lab"] = {"base_in": round(m_base_in, 4), "base_to_abl": round(m_b_to_a, 4), "abl_to_base": round(m_a_to_b, 4), "mean_delta": round((d1 + d2) / 2, 4)}
            for sl in labs:
                for tl in labs:
                    if sl == tl or base_splits[sl] is None or base_splits[tl] is None:
                        continue
                    sp_ta, _ = build_splits_strict(raw_dfs[(tl, name)], dedup=dedup, seed=42)
                    if sp_ta is None:
                        continue
                    m_bb = _eval(base_splits[sl][0], base_splits[sl][1], base_splits[tl][2])
                    m_ba = _eval(base_splits[sl][0], base_splits[sl][1], sp_ta[2])
                    cross_lab_deltas.append(m_ba - m_bb)
                    pair_details[f"{sl}_to_{tl}"] = {"base_base": round(m_bb, 4), "base_to_abl": round(m_ba, 4), "delta": round(m_ba - m_bb, 4)}
            mode_res[name] = {
                "same_lab_mean_delta_mcc": round(float(np.mean(same_lab_deltas)), 4),
                "same_lab_mean_abs_delta_mcc": round(float(np.mean(np.abs(same_lab_deltas))), 4),
                "same_lab_ci95": _boot_ci(same_lab_deltas),
                "cross_lab_mean_delta_mcc": round(float(np.mean(cross_lab_deltas)), 4),
                "cross_lab_mean_abs_delta_mcc": round(float(np.mean(np.abs(cross_lab_deltas))), 4),
                "cross_lab_ci95": _boot_ci(cross_lab_deltas),
                "details": pair_details,
            }
            print(f"  [{mode}] {name:16s}: same_lab Δ={mode_res[name]['same_lab_mean_delta_mcc']:+.4f} | cross_lab Δ={mode_res[name]['cross_lab_mean_delta_mcc']:+.4f}")
        results[mode] = mode_res

    out = {
        "purpose": "Single-setting ablations ONLY using src/pcap_extractors.py (validated against Zeek 7.0.5, NFStream 6.6.0, CICFlowMeter 0.5.0 in v11_python_validator_check.json).",
        "packet_cap_per_capture_lab1_lab2": 400000,
        "labs": labs,
        "models": MODELS,
        "seeds": SEEDS,
        "runtime_s": round(time.time() - t0, 1),
        "results": results,
    }
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(out, indent=2))
    print(f"Saved {OUT_JSON}")


if __name__ == "__main__":
    main()
