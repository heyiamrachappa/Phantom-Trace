#!/usr/bin/env python3
"""Stage 3 Pilot: Same Raw Captures, 2 Labs, 2 Extractors, 2 Models.

Follows frozen protocol: configs/stage3_pilot_protocol.yaml
Labs:
  - lab1: CTU Prague Stratosphere Lab (IoT-23 Capture-1-1 & Capture-3-1, exact Zeek 5-tuple+ts match)
  - lab2: Polytechnic of Leiria Farm-Flow (08_2022 + 09_2022 Normal & Port_Scanning raw PCAPs)
Extractors (applied to the EXACT SAME raw PCAPs):
  - ext_a_zeek_ip: IP bytes, dur/pkts IAT, drop dup SYN retransmits, 30s idle, no FIN split
  - ext_b_cic_payload: L4 payload bytes, exact packet IAT, keep all packets, 120s idle, FIN split
Models: random_forest, xgboost (5 seeds each).
"""

from __future__ import annotations

import io
import json
import sys
import time
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.features import FEATURES_5_CORE
from src.metrics import compute_classification_metrics
from src.models import fit_unified_model, predict_unified
from src.pcap_extractors import ExtractorConfig, extract_flows_from_stream, flows_to_df

OUT_PATH = ROOT / "results" / "stage3" / "stage3_pilot_results.json"
CACHE_DIR = ROOT / "data" / "mapped" / "stage3_extracted"

SEEDS = [42, 7, 13, 99, 2024]
MODELS = ["random_forest", "xgboost"]
MAX_TRAIN = 10000
MAX_VAL = 2000
MAX_TEST = 20000

EXT_A = ExtractorConfig(
    name="ext_a_zeek_ip",
    byte_mode="ip",
    iat_mode="dur_over_pkts",
    idle_timeout_s=30.0,
    active_timeout_s=120.0,
    fin_split=False,
    dedup_syn_retransmit=True,
    direction_mode="bidir",
    dedup_flows=False,
)
EXT_B = ExtractorConfig(
    name="ext_b_cic_payload",
    byte_mode="payload",
    iat_mode="exact",
    idle_timeout_s=120.0,
    active_timeout_s=120.0,
    fin_split=True,
    dedup_syn_retransmit=False,
    direction_mode="bidir",
    dedup_flows=False,
)


def _load_iot23_zeek_labels(conn_path: Path) -> dict[tuple, int]:
    """Build exact canonical 5-tuple -> label lookup from official conn.log.labeled (keeping unambiguous)."""
    raw_map: dict[tuple, set[int]] = {}
    with open(conn_path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            if not line or line.startswith("#"):
                continue
            parts = line.rstrip("\n").split("\t")
            if len(parts) < 21:
                continue
            # Last field contains whitespace-separated tunnel_parents, label, detailed-label
            tail = parts[20].split()
            if len(tail) < 2:
                continue
            lbl_str = tail[1]
            det_str = tail[2] if len(tail) >= 3 else "-"
            if lbl_str.lower() == "benign":
                y = 0
            elif "portscan" in det_str.lower():
                y = 1
            else:
                continue
            proto = 6 if parts[6] == "tcp" else (17 if parts[6] == "udp" else 0)
            if proto == 0:
                continue
            try:
                sp = int(parts[3])
                dp = int(parts[5])
            except ValueError:
                continue
            a, b = (parts[2], sp), (parts[4], dp)
            key = (a, b, proto) if a <= b else (b, a, proto)
            s = raw_map.get(key)
            if s is None:
                raw_map[key] = {y}
            else:
                s.add(y)
    return {k: next(iter(v)) for k, v in raw_map.items() if len(v) == 1}


def extract_lab1_iot23(cfg: ExtractorConfig) -> pd.DataFrame:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_p = CACHE_DIR / f"lab1_iot23_{cfg.name}.parquet"
    if cache_p.exists():
        return pd.read_parquet(cache_p)

    all_rows = []
    for cap in ("CTU-IoT-Malware-Capture-1-1", "CTU-IoT-Malware-Capture-3-1"):
        cap_dir = ROOT / "data" / "external" / "iot23" / cap
        lbl_map = _load_iot23_zeek_labels(cap_dir / "conn.log.labeled")
        with open(cap_dir / "capture.pcap", "rb") as fp:
            rows = extract_flows_from_stream(fp, cfg, label=None, capture_id=cap, max_packets=600000)
        matched = 0
        for r in rows:
            a, b = (r["src_ip"], r["src_port"]), (r["dst_ip"], r["dst_port"])
            key = (a, b, r["proto"]) if a <= b else (b, a, r["proto"])
            y = lbl_map.get(key)
            if y is not None:
                r["label"] = y
                all_rows.append(r)
                matched += 1
        print(f"  [lab1 {cfg.name}] {cap}: extracted={len(rows):,}, matched={matched:,}")

    df = flows_to_df(all_rows)
    df.to_parquet(cache_p, index=False)
    return df


def extract_lab2_farmflow(cfg: ExtractorConfig) -> pd.DataFrame:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_p = CACHE_DIR / f"lab2_farmflow_{cfg.name}.parquet"
    if cache_p.exists():
        return pd.read_parquet(cache_p)

    zpath = ROOT / "data" / "external" / "farmflow" / "farm-flow.zip"
    all_rows = []
    with zipfile.ZipFile(zpath) as z:
        names = sorted(z.namelist())
        norm_pcaps = [n for n in names if n.startswith("Captures/08_2022/Normal/") and n.endswith(".pcap")][:250]
        norm_pcaps += [n for n in names if n.startswith("Captures/09_2022/Normal/") and n.endswith(".pcap")][:250]
        scan_pcaps = [n for n in names if n.startswith("Captures/08_2022/Port_Scanning/") and n.endswith(".pcap")]
        scan_pcaps += [n for n in names if n.startswith("Captures/09_2022/Port_Scanning/") and n.endswith(".pcap")]

        for lbl, plist in ((0, norm_pcaps), (1, scan_pcaps)):
            cnt_f = 0
            for pname in plist:
                with z.open(pname) as raw_f:
                    buf = io.BytesIO(raw_f.read())
                rows = extract_flows_from_stream(buf, cfg, label=lbl, capture_id=pname)
                all_rows.extend(rows)
                cnt_f += len(rows)
            print(f"  [lab2 {cfg.name}] label={lbl}: pcaps={len(plist)}, flows={cnt_f:,}")

    df = flows_to_df(all_rows)
    df.to_parquet(cache_p, index=False)
    return df


def _balanced_split(df: pd.DataFrame, max_tr: int, max_va: int, max_te: int, seed: int = 42):
    y = df["label"].to_numpy(dtype=int)
    idx = np.arange(len(df))
    trv_idx, te_idx = train_test_split(idx, test_size=0.4, stratify=y, random_state=seed)
    tr_idx, va_idx = train_test_split(trv_idx, test_size=0.17, stratify=y[trv_idx], random_state=seed)

    rng = np.random.default_rng(seed)
    def _cap(arr, m):
        return rng.choice(arr, size=m, replace=False) if len(arr) > m else arr

    tr = df.iloc[_cap(tr_idx, max_tr)].reset_index(drop=True)
    va = df.iloc[_cap(va_idx, max_va)].reset_index(drop=True)
    te = df.iloc[_cap(te_idx, max_te)].reset_index(drop=True)
    return tr, va, te


def _eval_transfer(tr: pd.DataFrame, va: pd.DataFrame, te: pd.DataFrame, model: str) -> dict:
    Xtr = tr[FEATURES_5_CORE].to_numpy(dtype=np.float64)
    ytr = tr["label"].to_numpy(dtype=int)
    Xva = va[FEATURES_5_CORE].to_numpy(dtype=np.float64)
    yva = va["label"].to_numpy(dtype=int)
    Xte = te[FEATURES_5_CORE].to_numpy(dtype=np.float64)
    yte = te["label"].to_numpy(dtype=int)

    mccs, rocs, fprs, f1s = [], [], [], []
    for s in SEEDS:
        clf, _ = fit_unified_model(model, Xtr, ytr, Xva, yva, seed=s)
        yp, ypr, raw = predict_unified(clf, model, Xte)
        m = compute_classification_metrics(yte, yp, ypr, raw_score=raw)
        mccs.append(m["mcc"]); rocs.append(m["roc_auc"]); fprs.append(m["fpr"]); f1s.append(m["f1"])
    return {
        "mcc": {"mean": round(float(np.mean(mccs)), 4), "std": round(float(np.std(mccs)), 4)},
        "roc_auc": {"mean": round(float(np.mean(rocs)), 4), "std": round(float(np.std(rocs)), 4)},
        "fpr": {"mean": round(float(np.mean(fprs)), 4), "std": round(float(np.std(fprs)), 4)},
        "f1": {"mean": round(float(np.mean(f1s)), 4), "std": round(float(np.std(f1s)), 4)},
    }


def main() -> None:
    t0 = time.time()
    print("=== Stage 3 Pilot: Extracting 2 Labs x 2 Extractors from Identical Raw PCAPs ===")
    data = {
        ("lab1_iot23", "ext_a_zeek_ip"): extract_lab1_iot23(EXT_A),
        ("lab1_iot23", "ext_b_cic_payload"): extract_lab1_iot23(EXT_B),
        ("lab2_farmflow", "ext_a_zeek_ip"): extract_lab2_farmflow(EXT_A),
        ("lab2_farmflow", "ext_b_cic_payload"): extract_lab2_farmflow(EXT_B),
    }

    splits = {}
    summary_stats = {}
    for (lab, ext), df in data.items():
        tr, va, te = _balanced_split(df, MAX_TRAIN, MAX_VAL, MAX_TEST, seed=42)
        splits[(lab, ext)] = (tr, va, te)
        summary_stats[f"{lab}__{ext}"] = {
            "total_flows": int(len(df)),
            "pos_rate": round(float(df["label"].mean()), 4),
            "n_train": int(len(tr)),
            "n_val": int(len(va)),
            "n_test": int(len(te)),
            "dup_pct_5core": round(float(df[FEATURES_5_CORE].duplicated().mean() * 100), 2),
        }
        print(f"  Stats {lab}__{ext}: n={len(df):,}, prev={df['label'].mean():.4f}, dup%={summary_stats[f'{lab}__{ext}']['dup_pct_5core']}")

    results = {}
    keys = [("lab1_iot23", "ext_a_zeek_ip"), ("lab1_iot23", "ext_b_cic_payload"),
            ("lab2_farmflow", "ext_a_zeek_ip"), ("lab2_farmflow", "ext_b_cic_payload")]
    for src_lab, src_ext in keys:
        for tgt_lab, tgt_ext in keys:
            if src_lab == tgt_lab and src_ext == tgt_ext:
                regime = "within_lab_same_ext"
            elif src_lab == tgt_lab:
                regime = "same_lab_cross_ext"
            elif src_ext == tgt_ext:
                regime = "cross_lab_same_ext"
            else:
                regime = "cross_lab_cross_ext"
            ckey = f"{src_lab}:{src_ext} -> {tgt_lab}:{tgt_ext}"
            tr, va, _ = splits[(src_lab, src_ext)]
            _, _, te = splits[(tgt_lab, tgt_ext)]
            results[ckey] = {"regime": regime, "models": {}}
            for m in MODELS:
                res = _eval_transfer(tr, va, te, m)
                results[ckey]["models"][m] = res
                print(f"  [{regime:19s}] {ckey:68s} {m:13s} MCC={res['mcc']['mean']:+.4f} ROC={res['roc_auc']['mean']:.4f}")

    # Compute regime averages
    regime_avg = {}
    for reg in ("within_lab_same_ext", "same_lab_cross_ext", "cross_lab_same_ext", "cross_lab_cross_ext"):
        mccs = [v["models"][m]["mcc"]["mean"] for v in results.values() if v["regime"] == reg for m in MODELS]
        rocs = [v["models"][m]["roc_auc"]["mean"] for v in results.values() if v["regime"] == reg for m in MODELS]
        regime_avg[reg] = {
            "n_cells": len(mccs),
            "mean_mcc": round(float(np.mean(mccs)), 4),
            "mean_roc_auc": round(float(np.mean(rocs)), 4),
        }

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "protocol_ref": "configs/stage3_pilot_protocol.yaml",
        "seeds": SEEDS,
        "models": MODELS,
        "dataset_stats": summary_stats,
        "regime_averages": regime_avg,
        "combinations": results,
        "runtime_s": round(time.time() - t0, 1),
    }
    with open(OUT_PATH, "w") as f:
        json.dump(payload, f, indent=2)
    print(f"\n=== Stage 3 Regime Averages ===\n{json.dumps(regime_avg, indent=2)}")
    print(f"Saved {OUT_PATH} in {payload['runtime_s']:.1f}s")


if __name__ == "__main__":
    main()
