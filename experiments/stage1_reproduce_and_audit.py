#!/usr/bin/env python3
"""Stage 1: Clean headline-number reproduction + complete ROC AUC < 0.20 forensic audit.

Outputs: results/audit/stage1_audit_results.json
Never modifies any existing result files or tunes any model/threshold.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.features import FEATURES_5_CORE, FEATURES_11
from src.loaders import load_split
from src.metrics import compute_classification_metrics
from src.models import (
    SEEDS,
    fit_unified_model,
    needs_scaling,
    predict_unified,
    scale_features,
)

OUT_PATH = ROOT / "results" / "audit" / "stage1_audit_results.json"


def _load(rel: str) -> dict:
    with open(ROOT / rel) as f:
        return json.load(f)


def scan_all_low_roc(threshold: float = 0.20) -> list[dict]:
    found: list[dict] = []

    pb = _load("results/metrics/primary_benchmark.json")
    for cohort, scs in pb["results"].items():
        for schema, mods in scs.items():
            for model, d in mods.items():
                roc = d.get("roc_auc", {}).get("mean")
                if roc is not None and roc < threshold:
                    found.append({
                        "source": "primary_benchmark.json",
                        "cohort": cohort,
                        "schema": schema,
                        "model": model,
                        "roc_auc": roc,
                        "mcc": d.get("mcc", {}).get("mean"),
                        "f1": d.get("f1", {}).get("mean"),
                    })

    dos = _load("results/metrics/dos_cross_dataset.json")
    for cohort, scs in dos.get("results", dos).items():
        if not isinstance(scs, dict):
            continue
        for schema, mods in scs.items():
            if not isinstance(mods, dict):
                continue
            for model, d in mods.items():
                if not isinstance(d, dict) or not isinstance(d.get("roc_auc"), dict):
                    continue
                roc = d["roc_auc"].get("mean")
                if roc is not None and roc < threshold:
                    found.append({
                        "source": "dos_cross_dataset.json",
                        "cohort": cohort,
                        "schema": schema,
                        "model": model,
                        "roc_auc": roc,
                        "mcc": d.get("mcc", {}).get("mean"),
                        "f1": d.get("f1", {}).get("mean"),
                    })

    ext = _load("results/metrics/v9_external_iot23_validation.json")
    for r in ext["per_observation_rows"]:
        if r["target_roc_auc"] < threshold:
            found.append({
                "source": "v9_external_iot23_validation.json",
                "cohort": r["cohort"],
                "schema": r["schema"],
                "model": r["model"],
                "roc_auc": r["target_roc_auc"],
                "mcc": r["target_mcc"],
                "f1": r["target_f1"],
            })

    ba = _load("results/ablation/v9_byte_definition_ablation.json")
    for k, v in ba["part_a_exact_pcap_iot23"].items():
        for mode in ("payload_bytes", "ip_bytes"):
            for m, d in v[mode].items():
                if d["roc_auc"] < threshold:
                    found.append({
                        "source": f"v9_byte_definition_ablation.json:{mode}",
                        "cohort": k,
                        "schema": "5_core",
                        "model": m,
                        "roc_auc": d["roc_auc"],
                        "mcc": d["mcc"],
                        "f1": None,
                    })

    uc = _load("results/ablation/unit_cleaning_dedup.json")
    for section in ("raw_vs_cleaned_cic", "unit_ablation"):
        for k, v in uc.get(section, {}).items():
            if not isinstance(v, dict):
                continue
            for m, d in v.items():
                if isinstance(d, dict) and isinstance(d.get("roc_auc"), dict):
                    roc = d["roc_auc"].get("mean")
                    if roc is not None and roc < threshold:
                        found.append({
                            "source": f"unit_cleaning_dedup.json:{section}",
                            "cohort": k,
                            "schema": "-",
                            "model": m,
                            "roc_auc": roc,
                            "mcc": d.get("mcc", {}).get("mean"),
                            "f1": d.get("f1", {}).get("mean"),
                        })
    return found


def diagnose_iot23_cap1_payload_mismatch() -> dict:
    m = pd.read_parquet(ROOT / "data/mapped/iot23_pcap_matched_all.parquet")
    c1 = m[m["scenario"] == "CTU-IoT-Malware-Capture-1-1"].copy()
    c1["dp"] = c1["z_payload_bytes"] - c1["flow_bytes_payload"]
    c1["di"] = c1["z_ip_bytes"] - c1["flow_bytes_ip"]
    c1["dk"] = c1["z_pkts"] - c1["flow_packet_count"]

    by_proto = {}
    for pv, pn in [(17, "UDP"), (6, "TCP")]:
        sub = c1[c1["proto"] == pv]
        by_proto[pn] = {
            "n_flows": int(len(sub)),
            "payload_exact_match_pct": round(float((sub["dp"] == 0).mean() * 100), 2),
            "z_payload_zero_pct": round(float((sub["z_payload_bytes"] == 0).mean() * 100), 2),
            "pcap_payload_zero_pct": round(float((sub["flow_bytes_payload"] == 0).mean() * 100), 2),
            "ip_exact_match_pct": round(float((sub["di"] == 0).mean() * 100), 2),
            "pkts_exact_match_pct": round(float((sub["dk"] == 0).mean() * 100), 2),
            "top_payload_diffs_zeek_minus_pcap": {str(k): int(v) for k, v in sub["dp"].value_counts().head(5).items()},
            "top_ip_diffs_zeek_minus_pcap": {str(k): int(v) for k, v in sub["di"].value_counts().head(5).items()},
        }
    return {
        "n_matched_flows": int(len(c1)),
        "by_proto": by_proto,
        "root_cause_summary": (
            "UDP (66.1%): 399,640 1-pkt benign 12B-payload UDP flows have z_payload_bytes=0 in Zeek "
            "(99.51% zero) while PCAP extracts 12B payload (dp=-12.0) and matches IP bytes 99.88%. "
            "TCP (33.9%): payload matches Zeek 99.68%, while 187,965 flows (91.2%) have di=-120.0 "
            "(2 extra 60B TCP SYN retransmits seen in PCAP but omitted by Zeek)."
        ),
    }


def diagnose_unsw_iat_and_cic18_dos() -> dict:
    df_u = load_split("unsw_to_cic", "train")
    nz = df_u[(df_u["flow_packet_count"] >= 4) & (df_u["flow_duration"] > 0.01)].copy()
    nz["iat_ratio"] = nz["flow_interval_mean"] / (nz["flow_duration"] / nz["flow_packet_count"])

    df_c18 = load_split("dos_cic17_to_cic18", "test")
    df_c17 = load_split("dos_cic17_to_cic18", "train")
    return {
        "unsw_iat_bug": {
            "median_iat_over_dur_per_pkt": round(float(nz["iat_ratio"].median()), 3),
            "p25": round(float(nz["iat_ratio"].quantile(0.25)), 3),
            "p75": round(float(nz["iat_ratio"].quantile(0.75)), 3),
            "frac_gt_1_8": round(float((nz["iat_ratio"] > 1.8).mean()), 4),
            "frac_lt_0_6": round(float((nz["iat_ratio"] < 0.6).mean()), 4),
            "cause": "src/features.py:map_unsw_df averages per-direction (sinpkt + dinpkt) / 2 instead of bidirectional dur / (spkts + dpkts - 1).",
        },
        "cic18_dos_zero_bytes": {
            atk: {
                "n": int(len(g)),
                "median_pkts": round(float(g["flow_packet_count"].median()), 2),
                "median_bytes": round(float(g["flow_bytes"].median()), 2),
                "median_dur_s": round(float(g["flow_duration"].median()), 4),
                "pct_zero_bytes": round(float((g["flow_bytes"] == 0).mean() * 100), 2),
            }
            for atk, g in df_c18.groupby("attack_type")
        },
        "cic17_dos_medians": {
            atk: {
                "n": int(len(g)),
                "median_pkts": round(float(g["flow_packet_count"].median()), 2),
                "median_bytes": round(float(g["flow_bytes"].median()), 2),
                "median_dur_s": round(float(g["flow_duration"].median()), 4),
            }
            for atk, g in df_c17.groupby("attack_type")
        },
    }


def reproduce_headlines() -> list[dict]:
    pb = _load("results/metrics/primary_benchmark.json")
    cases = [
        ("time_wise", "5_core", "xgboost"),
        ("time_wise", "5_core", "svm"),
        ("unsw_to_cic", "5_core", "xgboost"),
        ("unsw_to_cic", "5_core", "svm"),
        ("unsw_to_cic", "11_si", "svm"),
        ("hikari_21_to_22_longitudinal", "11_si", "svm"),
        ("hikari_21_to_22_longitudinal", "5_core", "xgboost"),
        ("host_wise_balanced", "5_core", "random_forest"),
    ]
    rows = []
    for cohort, schema, model in cases:
        fcols = FEATURES_5_CORE if schema == "5_core" else FEATURES_11
        tr = load_split(cohort, "train")
        va = load_split(cohort, "val")
        te = load_split(cohort, "test")
        Xtr = tr[fcols].to_numpy(dtype=np.float64)
        Xva = va[fcols].to_numpy(dtype=np.float64)
        Xte = te[fcols].to_numpy(dtype=np.float64)
        ytr = tr["label"].to_numpy(dtype=int)
        yva = va["label"].to_numpy(dtype=int)
        yte = te["label"].to_numpy(dtype=int)
        if needs_scaling(model):
            Xtr, Xva, Xte, _ = scale_features(Xtr, Xva, Xte)
        slist = [SEEDS[0]] if model == "svm" else SEEDS
        mccs, rocs, fprs = [], [], []
        for s in slist:
            clf, _ = fit_unified_model(model, Xtr, ytr, Xva, yva, seed=s)
            yp, ypr, raw = predict_unified(clf, model, Xte)
            m = compute_classification_metrics(yte, yp, ypr, raw_score=raw)
            mccs.append(m["mcc"])
            rocs.append(m["roc_auc"])
            fprs.append(m["fpr"])
        saved = pb["results"][cohort][schema][model]
        rm, rr, rf = float(np.mean(mccs)), float(np.mean(rocs)), float(np.mean(fprs))
        dm = round(rm - saved["mcc"]["mean"], 4)
        dr = round(rr - saved["roc_auc"]["mean"], 4)
        df = round(rf - saved["fpr"]["mean"], 4)
        exact = max(abs(dm), abs(dr), abs(df)) <= 0.0005
        rec = {
            "cohort": cohort,
            "schema": schema,
            "model": model,
            "n_seeds": len(slist),
            "reproduced_mcc": round(rm, 4),
            "saved_mcc": saved["mcc"]["mean"],
            "delta_mcc": dm,
            "reproduced_roc_auc": round(rr, 4),
            "saved_roc_auc": saved["roc_auc"]["mean"],
            "delta_roc_auc": dr,
            "reproduced_fpr": round(rf, 4),
            "saved_fpr": saved["fpr"]["mean"],
            "delta_fpr": df,
            "exact_match": exact,
        }
        rows.append(rec)
        print(f"  [{'EXACT' if exact else 'DIFF '}] {cohort:28s} {schema:6s} {model:13s} | MCC {rm:+.4f} vs {saved['mcc']['mean']:+.4f} (Δ={dm:+.4f}) | ROC {rr:.4f} vs {saved['roc_auc']['mean']:.4f} (Δ={dr:+.4f})")
    return rows


def main() -> None:
    t0 = time.time()
    print("=== Stage 1a: Scanning all results/ JSONs for ROC AUC < 0.20 ===")
    low = scan_all_low_roc(0.20)
    print(f"  Total entries < 0.20: {len(low)}")

    print("=== Stage 1b: Diagnosing IoT-23 capture 1-1 payload mismatch ===")
    cap1_diag = diagnose_iot23_cap1_payload_mismatch()
    print(" ", cap1_diag["root_cause_summary"])

    print("=== Stage 1c: Diagnosing UNSW IAT bug & CIC-2018 DoS zero-byte artifact ===")
    def_diag = diagnose_unsw_iat_and_cic18_dos()
    print(f"  UNSW median iat/(dur/pkts) = {def_diag['unsw_iat_bug']['median_iat_over_dur_per_pkt']}")

    print("=== Stage 1d: Reproducing 8 headline benchmark cells ===")
    repro = reproduce_headlines()

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "stage": "Stage 1: Error Audit & Headline Reproduction",
        "low_roc_count_lt_0_20": len(low),
        "low_roc_entries": low,
        "iot23_cap1_payload_diagnosis": cap1_diag,
        "feature_definition_diagnoses": def_diag,
        "headline_reproduction": repro,
        "runtime_s": round(time.time() - t0, 1),
    }
    with open(OUT_PATH, "w") as f:
        json.dump(payload, f, indent=2)
    print(f"\nSaved {OUT_PATH} in {payload['runtime_s']:.1f}s")


if __name__ == "__main__":
    main()
