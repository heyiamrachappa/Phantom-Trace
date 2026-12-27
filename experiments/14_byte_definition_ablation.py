#!/usr/bin/env python3
"""Task 4: Byte-Definition Ablation (Payload Bytes vs. IP-Level Bytes).

Part A (Exact PCAP Re-Extraction):
  Compares true PCAP-extracted payload bytes vs. IP-level bytes on the EXACT SAME
  matched CTU Prague IoT-23 flows (cap1, cap3, cap34) transferring from existing
  corpora (CIC-IDS-2017 payload-byte source, UNSW-NB15 IP-byte source,
  NF-ToN-IoT-v2 IP-byte source, HIKARI-2021).

Part B (Clearly Labeled Header-Offset Estimate):
  Where raw PCAPs are unavailable locally (CIC-IDS-2017, UNSW-NB15, NF-ToN-IoT-v2),
  evaluates a fixed 40-byte/packet IPv4+TCP header-offset ESTIMATE:
    - CIC-IDS-2017 payload -> estimated IP-level: flow_bytes + 40 * flow_packet_count
    - UNSW-NB15 / ToN IP-level -> estimated payload: max(0, flow_bytes - 40 * flow_packet_count)
  Explicitly tagged as estimation_method='header_offset_estimate_40B_per_pkt' (NOT PCAP re-extraction).
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.features import FEATURES_5_CORE
from src.loaders import load_split
from src.metrics import compute_classification_metrics
from src.models import DETERMINISTIC_MODELS, fit_unified_model, needs_scaling, predict_unified, scale_features

RESULTS_DIR = ROOT / "results"
MAPPED_DIR = ROOT / "data" / "mapped"
MODELS = ["random_forest", "xgboost", "lightgbm", "catboost", "svm", "mlp"]
SEEDS = [42, 7, 13, 99, 2024]
HEADER_EST_BYTES = 40.0


def _eval_pair(df_tr, df_va, df_te, feat_cols, label_prefix):
    X_tr_raw = df_tr[feat_cols].to_numpy(dtype=np.float64)
    y_tr = df_tr["label"].to_numpy(dtype=int)
    X_va_raw = df_va[feat_cols].to_numpy(dtype=np.float64)
    y_va = df_va["label"].to_numpy(dtype=int)
    X_te_raw = df_te[feat_cols].to_numpy(dtype=np.float64)
    y_te = df_te["label"].to_numpy(dtype=int)

    out = {}
    for mname in MODELS:
        slist = [SEEDS[0]] if mname in DETERMINISTIC_MODELS else SEEDS
        if needs_scaling(mname):
            Xtr, Xva, Xte, _ = scale_features(X_tr_raw, X_va_raw, X_te_raw)
        else:
            Xtr, Xva, Xte = X_tr_raw, X_va_raw, X_te_raw
        mccs, fprs, rocs = [], [], []
        for s in slist:
            obj, _ = fit_unified_model(mname, Xtr, y_tr, Xva, y_va, seed=s)
            yp, ypr, raw = predict_unified(obj, mname, Xte)
            mets = compute_classification_metrics(y_te, yp, ypr, raw_score=raw)
            mccs.append(mets["mcc"])
            fprs.append(mets["fpr"])
            rocs.append(mets["roc_auc"])
        out[mname] = {
            "mcc": round(float(np.mean(mccs)), 4),
            "mcc_std": round(float(np.std(mccs)), 4),
            "fpr": round(float(np.mean(fprs)), 4),
            "roc_auc": round(float(np.mean(rocs)), 4),
        }
    return out


def _apply_header_offset(df: pd.DataFrame, direction: str) -> pd.DataFrame:
    d = df.copy()
    pkts = np.maximum(d["flow_packet_count"].to_numpy(dtype=np.float64), 0.0)
    b = np.maximum(d["flow_bytes"].to_numpy(dtype=np.float64), 0.0)
    if direction == "add_40":
        new_b = b + HEADER_EST_BYTES * pkts
    elif direction == "sub_40":
        new_b = np.maximum(0.0, b - HEADER_EST_BYTES * pkts)
    else:
        raise ValueError(direction)
    d["flow_bytes"] = new_b
    d["flow_size_mean"] = np.where(pkts > 0, new_b / np.maximum(pkts, 1.0), 0.0)
    return d


def main() -> None:
    t0 = time.time()
    out = {
        "task": "Task 4: Byte-definition ablation (payload vs IP-level bytes)",
        "seeds": SEEDS,
        "models": MODELS,
        "part_a_exact_pcap_iot23": {},
        "part_b_header_offset_estimate_existing": {},
    }

    print("=== Part A: Exact PCAP Re-Extracted Payload vs IP Bytes (IoT-23) ===")
    sources = {
        "cic17_payload_src": "cic_to_unsw",
        "unsw_ip_src": "unsw_to_cic",
        "ton_ip_src": "host_wise_balanced",
        "hikari21": "hikari_21_to_22_longitudinal",
    }
    pcap_targets = [
        ("cap1", "iot23_recon_cap1_payload_si.parquet", "iot23_recon_cap1_ip_si.parquet", 100000),
        ("cap3", "iot23_recon_cap3_payload_si.parquet", "iot23_recon_cap3_ip_si.parquet", None),
        ("cap34_dos", "iot23_dos_cap34_payload_si.parquet", "iot23_dos_cap34_ip_si.parquet", None),
    ]
    for tname, pfile, ifile, max_n in pcap_targets:
        df_p = pd.read_parquet(MAPPED_DIR / pfile)
        df_i = pd.read_parquet(MAPPED_DIR / ifile)
        assert len(df_p) == len(df_i), f"Row mismatch for {tname}"
        if max_n is not None and len(df_p) > max_n:
            idx = df_p.sample(n=max_n, random_state=42).index
            df_p = df_p.loc[idx].reset_index(drop=True)
            df_i = df_i.loc[idx].reset_index(drop=True)
        for sname, src_cohort in sources.items():
            df_tr = load_split(src_cohort, "train")
            df_va = load_split(src_cohort, "val")
            key = f"{sname}_to_iot23_{tname}"
            print(f"  {key} (n={len(df_p):,})")
            res_p = _eval_pair(df_tr, df_va, df_p, FEATURES_5_CORE, "payload")
            res_i = _eval_pair(df_tr, df_va, df_i, FEATURES_5_CORE, "ip")
            deltas = {
                m: {
                    "delta_mcc_ip_minus_payload": round(res_i[m]["mcc"] - res_p[m]["mcc"], 4),
                    "delta_roc_ip_minus_payload": round(res_i[m]["roc_auc"] - res_p[m]["roc_auc"], 4),
                }
                for m in MODELS
            }
            out["part_a_exact_pcap_iot23"][key] = {
                "method": "exact_pcap_reextraction",
                "n_eval": len(df_p),
                "target_prev": round(float(df_p["label"].mean()), 4),
                "payload_bytes": res_p,
                "ip_bytes": res_i,
                "delta_ip_minus_payload": deltas,
            }

    print("\n=== Part B: Header-Offset Estimate (40 B/pkt, NO Raw PCAPs) ===")
    est_cases = [
        ("unsw_to_cic", "unsw_ip_minus_40B_to_cic_payload", "sub_40", "source"),
        ("unsw_to_cic", "unsw_ip_to_cic_payload_plus_40B", "add_40", "target"),
        ("cic_to_unsw", "cic_payload_plus_40B_to_unsw_ip", "add_40", "source"),
        ("cic_to_unsw", "cic_payload_to_unsw_ip_minus_40B", "sub_40", "target"),
        ("cic_to_ton", "cic_payload_plus_40B_to_ton_ip", "add_40", "source"),
        ("cic_to_ton", "cic_payload_to_ton_ip_minus_40B", "sub_40", "target"),
    ]
    for cohort, label, direction, side in est_cases:
        df_tr = load_split(cohort, "train")
        df_va = load_split(cohort, "val")
        df_te = load_split(cohort, "test")
        print(f"  {label} ({cohort})")
        res_base = _eval_pair(df_tr, df_va, df_te, FEATURES_5_CORE, "baseline")
        if side == "source":
            df_tr_m = _apply_header_offset(df_tr, direction)
            df_va_m = _apply_header_offset(df_va, direction)
            df_te_m = df_te
        else:
            df_tr_m, df_va_m = df_tr, df_va
            df_te_m = _apply_header_offset(df_te, direction)
        res_est = _eval_pair(df_tr_m, df_va_m, df_te_m, FEATURES_5_CORE, "header_offset")
        deltas = {
            m: {
                "delta_mcc": round(res_est[m]["mcc"] - res_base[m]["mcc"], 4),
                "delta_roc": round(res_est[m]["roc_auc"] - res_base[m]["roc_auc"], 4),
            }
            for m in MODELS
        }
        out["part_b_header_offset_estimate_existing"][label] = {
            "cohort": cohort,
            "estimation_method": "header_offset_estimate_40B_per_pkt",
            "warning": "Approximate fixed 40-byte IPv4+TCP header-offset estimate; NOT exact PCAP re-extraction.",
            "modified_side": side,
            "direction": direction,
            "baseline": res_base,
            "header_offset_adjusted": res_est,
            "delta_adjusted_minus_baseline": deltas,
        }

    out["runtime_s"] = round(time.time() - t0, 1)
    out_path = RESULTS_DIR / "ablation" / "v9_byte_definition_ablation.json"
    with open(out_path, "w") as f:
        json.dump(out, f, indent=2)
    print(f"\nSaved {out_path} in {out['runtime_s']:.1f}s")


if __name__ == "__main__":
    main()
