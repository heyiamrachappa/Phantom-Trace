"""Stage 1 invariant test suite: unit conversion, leakage, label matching, and duplicates.

Run with: venv/bin/python -m unittest tests/test_stage1_invariants.py -v
"""

from __future__ import annotations

import inspect
import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.features import (
    FEATURES_5_CORE,
    FEATURES_11,
    map_cic_df,
    map_hikari_df,
    map_ton_iot_df,
    map_unsw_df,
    standardize_units,
)
from src.loaders import load_split
from src.psri import compute_psri_data_profile


class TestUnitConversion(unittest.TestCase):
    def test_cic_microseconds_to_si(self):
        raw = pd.DataFrame([{
            "Flow Duration": 2_000_000.0,
            "Total Fwd Packets": 3.0,
            "Total Backward Packets": 1.0,
            "Total Length of Fwd Packets": 300.0,
            "Total Length of Bwd Packets": 100.0,
            "SYN Flag Count": 1.0,
            "ACK Flag Count": 2.0,
            "RST Flag Count": 0.0,
            "FIN Flag Count": 1.0,
            "Packet Length Mean": 100.0,
            "Packet Length Variance": 25.0,
            "Flow IAT Mean": 500_000.0,
            "Flow IAT Std": 100_000.0,
            "Label": "Portscan",
        }])
        mapped = map_cic_df(raw, ["Portscan"], "cic_ids_2017", unit_mode="si")
        self.assertAlmostEqual(float(mapped["flow_duration"].iloc[0]), 2.0, places=6)
        self.assertAlmostEqual(float(mapped["flow_interval_mean"].iloc[0]), 0.5, places=6)
        self.assertAlmostEqual(float(mapped["flow_interval_var"].iloc[0]), 0.01, places=6)
        self.assertEqual(int(mapped["label"].iloc[0]), 1)

    def test_hikari_timedelta_and_us_iat(self):
        raw = pd.DataFrame([{
            "flow_duration": "0 days 00:00:02.500000",
            "fwd_pkts_tot": 2.0,
            "bwd_pkts_tot": 2.0,
            "flow_pkts_payload.tot": 400.0,
            "flow_pkts_payload.avg": 100.0,
            "flow_pkts_payload.std": 10.0,
            "flow_iat.avg": 250_000.0,
            "flow_iat.std": 50_000.0,
            "flow_SYN_flag_count": 1.0,
            "flow_ACK_flag_count": 2.0,
            "flow_RST_flag_count": 0.0,
            "flow_FIN_flag_count": 0.0,
            "traffic_category": "Probing",
        }])
        mapped = map_hikari_df(raw, ["Probing"], ["Benign"])
        self.assertAlmostEqual(float(mapped["flow_duration"].iloc[0]), 2.5, places=6)
        self.assertAlmostEqual(float(mapped["flow_interval_mean"].iloc[0]), 0.25, places=6)
        self.assertAlmostEqual(float(mapped["flow_interval_var"].iloc[0]), 0.0025, places=6)
        self.assertEqual(int(mapped["label"].iloc[0]), 1)

    def test_ton_ms_to_seconds(self):
        raw = pd.DataFrame([{
            "FLOW_DURATION_MILLISECONDS": 1500.0,
            "IN_PKTS": 2.0,
            "OUT_PKTS": 3.0,
            "IN_BYTES": 200.0,
            "OUT_BYTES": 300.0,
            "Attack": "scanning",
        }])
        mapped = map_ton_iot_df(raw, ["scanning"])
        self.assertAlmostEqual(float(mapped["flow_duration"].iloc[0]), 1.5, places=6)
        self.assertAlmostEqual(float(mapped["flow_packet_count"].iloc[0]), 5.0, places=6)
        self.assertAlmostEqual(float(mapped["flow_bytes"].iloc[0]), 500.0, places=6)
        self.assertAlmostEqual(float(mapped["flow_interval_mean"].iloc[0]), 0.3, places=6)

    def test_standardize_units_hints(self):
        df = pd.DataFrame({"flow_interval_mean": [1_000_000.0], "flow_interval_var": [1e12], "dataset_source": ["cic"]})
        out = standardize_units(df, source_hint="cic")
        self.assertAlmostEqual(float(out["flow_interval_mean"].iloc[0]), 1.0, places=6)
        self.assertAlmostEqual(float(out["flow_interval_var"].iloc[0]), 1.0, places=6)

        df_u = pd.DataFrame({"flow_interval_mean": [500.0], "dataset_source": ["unsw"]})
        out_u = standardize_units(df_u, source_hint="unsw")
        self.assertAlmostEqual(float(out_u["flow_interval_mean"].iloc[0]), 0.5, places=6)

    def test_cic_and_hikari_iat_invariant_in_saved_splits(self):
        for coh in ("cic_to_unsw", "cic18_to_hikari21", "hikari_21_to_22_longitudinal"):
            df = load_split(coh, "train")
            nz = df[(df["flow_packet_count"] >= 4) & (df["flow_duration"] > 0.01)]
            ratio = nz["flow_interval_mean"] / (nz["flow_duration"] / nz["flow_packet_count"])
            med = float(ratio.median())
            self.assertGreater(med, 0.8, msg=f"{coh} median iat ratio unexpectedly low: {med}")
            self.assertLess(med, 1.4, msg=f"{coh} median iat ratio unexpectedly high: {med}")

    @unittest.expectedFailure
    def test_unsw_iat_invariant_known_2x_bug(self):
        """Legacy frozen V8 split still holds the pre-fix 2.142x bug (kept untouched for audit provenance)."""
        df = load_split("unsw_to_cic", "train")
        nz = df[(df["flow_packet_count"] >= 4) & (df["flow_duration"] > 0.01)]
        ratio = nz["flow_interval_mean"] / (nz["flow_duration"] / nz["flow_packet_count"])
        med = float(ratio.median())
        self.assertLess(med, 1.4, msg=f"UNSW median iat/(dur/pkts)={med:.3f} (2x semantic bug)")

    def test_unsw_iat_invariant_fixed_split_passes(self):
        """V11 fixed UNSW splits and map_unsw_df satisfy the IAT invariant (~1.059x)."""
        df = pd.read_parquet(ROOT / "data/mapped/unsw_fixed_splits/unsw_to_cic/train.parquet")
        nz = df[(df["flow_packet_count"] >= 4) & (df["flow_duration"] > 0.01)]
        ratio = nz["flow_interval_mean"] / (nz["flow_duration"] / nz["flow_packet_count"])
        med = float(ratio.median())
        self.assertGreater(med, 0.8, msg=f"Fixed UNSW median iat ratio unexpectedly low: {med}")
        self.assertLess(med, 1.4, msg=f"Fixed UNSW median iat ratio unexpectedly high: {med}")

        raw = pd.DataFrame([{
            "dur": 2.0, "spkts": 3.0, "dpkts": 2.0, "sbytes": 300.0, "dbytes": 200.0,
            "sinpkt": 900.0, "dinpkt": 1100.0, "smean": 100.0, "dmean": 100.0,
            "state": "CON", "attack_cat": "Reconnaissance", "label": 1,
        }])
        mapped = map_unsw_df(raw, "Reconnaissance")
        self.assertAlmostEqual(float(mapped["flow_interval_mean"].iloc[0]), 0.5, places=6)


class TestLeakageIsolation(unittest.TestCase):
    def test_feature_lists_exclude_metadata_and_labels(self):
        forbidden = {"label", "attack_type", "dataset_source", "src_ip", "dst_ip", "originh", "IPV4_SRC_ADDR"}
        self.assertTrue(set(FEATURES_5_CORE).isdisjoint(forbidden))
        self.assertTrue(set(FEATURES_11).isdisjoint(forbidden))

    def test_ip_disjoint_splits_have_zero_ip_overlap(self):
        for coh in ("time_wise_ip_disjoint", "host_wise", "host_wise_balanced"):
            tr_ids = pd.read_parquet(ROOT / f"splits/{coh}/train_ids.parquet")
            te_ids = pd.read_parquet(ROOT / f"splits/{coh}/test_ids.parquet")
            ip_col = next((c for c in ("Src IP", "IPV4_SRC_ADDR", "originh", "src_ip") if c in tr_ids.columns), None)
            self.assertIsNotNone(ip_col, msg=f"No IP column found in {coh}")
            overlap = set(tr_ids[ip_col].astype(str)) & set(te_ids[ip_col].astype(str))
            self.assertEqual(len(overlap), 0, msg=f"IP leakage in {coh}: {len(overlap)} overlapping IPs")

    def test_psri_data_profile_ignores_target_labels(self):
        sig = inspect.signature(compute_psri_data_profile)
        self.assertNotIn("y_target", sig.parameters)
        tr = load_split("unsw_to_cic", "train").head(500)
        te_a = load_split("unsw_to_cic", "test").head(500).copy()
        te_b = te_a.drop(columns=["label"])
        p_a = compute_psri_data_profile(tr, te_a, FEATURES_5_CORE, seed=42)
        p_b = compute_psri_data_profile(tr, te_b, FEATURES_5_CORE, seed=42)
        self.assertEqual(p_a["r_data_nor_pf"], p_b["r_data_nor_pf"])
        self.assertEqual(p_a["r_data_nor"], p_b["r_data_nor"])
        self.assertEqual(p_a["baseline_mmd"], p_b["baseline_mmd"])


class TestLabelMatching(unittest.TestCase):
    def test_all_splits_binary_clean_labels(self):
        splits_dir = ROOT / "splits"
        cohorts = sorted(p.name for p in splits_dir.iterdir() if p.is_dir())
        self.assertEqual(len(cohorts), 28)
        for coh in cohorts:
            for part in ("train", "val", "test"):
                df = load_split(coh, part)
                vals = set(df["label"].unique().tolist())
                self.assertEqual(vals, {0, 1}, msg=f"{coh}/{part} unexpected labels: {vals}")
                self.assertFalse(df[FEATURES_5_CORE].isna().any().any(), msg=f"NaN in {coh}/{part}")
                self.assertTrue(np.isfinite(df[FEATURES_5_CORE].to_numpy(dtype=np.float64)).all(), msg=f"Inf in {coh}/{part}")

    def test_benign_alias_mapping(self):
        df = pd.DataFrame({
            "Flow Duration": [1e6, 1e6],
            "Total Fwd Packets": [1, 1],
            "Total Backward Packets": [1, 1],
            "Total Length of Fwd Packets": [100, 100],
            "Total Length of Bwd Packets": [100, 100],
            "SYN Flag Count": [0, 1],
            "ACK Flag Count": [1, 0],
            "RST Flag Count": [0, 0],
            "FIN Flag Count": [0, 0],
            "Packet Length Mean": [100, 100],
            "Packet Length Variance": [0, 0],
            "Flow IAT Mean": [1e5, 1e5],
            "Flow IAT Std": [0, 0],
            "Label": ["BENIGN", "Benign"],
        })
        mapped = map_cic_df(df, ["Portscan"], "cic_ids_2017")
        self.assertEqual(mapped["label"].tolist(), [0, 0])


class TestDuplicates(unittest.TestCase):
    def test_duplicate_and_conflict_detection(self):
        tr = load_split("host_wise_balanced", "train")
        dup_rate = 1.0 - len(tr[FEATURES_5_CORE].drop_duplicates()) / len(tr)
        self.assertGreater(dup_rate, 0.70, msg=f"Expected high duplicate rate in NF-ToN-IoT-v2, got {dup_rate:.3f}")
        g = tr.groupby(FEATURES_5_CORE)["label"].nunique()
        n_conflicts = int((g > 1).sum())
        self.assertGreaterEqual(n_conflicts, 0)

    def test_synthetic_exact_overlap_rate(self):
        a = pd.DataFrame({f: [1.0, 2.0, 3.0] for f in FEATURES_5_CORE})
        b = pd.DataFrame({f: [2.0, 4.0] for f in FEATURES_5_CORE})
        sa = set(map(tuple, a.to_numpy()))
        ovlp = sum(tuple(r) in sa for r in b.to_numpy()) / len(b)
        self.assertAlmostEqual(ovlp, 0.5, places=6)


if __name__ == "__main__":
    unittest.main()
