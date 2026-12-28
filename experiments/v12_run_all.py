#!/usr/bin/env python3
import argparse
import json
import sys
import time
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import ks_2samp, wasserstein_distance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import matthews_corrcoef, roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.metrics import compute_classification_metrics
from src.models import fit_unified_model, predict_unified

DATA_DIR = ROOT / "data" / "mapped" / "v12_widened"
OUT_DIR = ROOT / "results" / "v12_revision"
OUT_DIR.mkdir(parents=True, exist_ok=True)

FEATURES_5_CORE = [
    "flow_duration",
    "flow_packet_count",
    "flow_bytes",
    "flow_size_mean",
    "flow_interval_mean",
]
FEATURES_WIDENED = FEATURES_5_CORE + [
    "fwd_pkt_ratio", "bwd_pkt_ratio", "fwd_byte_ratio", "bwd_byte_ratio",
    "fin_cnt", "syn_cnt", "rst_cnt", "ack_cnt",
    "fin_ratio", "syn_ratio", "rst_ratio", "ack_ratio",
]

TOOLS = [
    "zeek_7_0_5_ip",
    "zeek_7_0_5_payload",
    "nfstream_6_6_0_frame",
    "nfstream_6_6_0_ip",
    "cicflowmeter_0_5_0",
]
MODELS = ["random_forest", "xgboost", "logistic_regression"]
SEEDS = [42, 7, 13, 99, 2024]
MAX_TRAIN, MAX_VAL, MAX_TEST = 8000, 2000, 15000

SOURCE_META = {
    "lab1_ctu_iot23": {
        "institution": "CTU Prague Stratosphere Lab (Czechia)",
        "attack_types": "PartOfAHorizontalPortScan vs Benign",
        "split_rule": "capture_disjoint (Capture-1-1 vs Capture-3-1)",
    },
    "lab2_farmflow": {
        "institution": "Polytechnic of Leiria (Portugal)",
        "attack_types": "Port_Scanning vs Normal",
        "split_rule": "capture_month_disjoint (08_2022 vs 09_2022 *_original.pcap)",
    },
    "lab3_dapt2020_asu": {
        "institution": "Arizona State University (USA)",
        "attack_types": "Web/Nmap Recon (gobuster/Nikto/sqlmap/Nmap) vs Benign",
        "split_rule": "chronological_time_disjoint (day1+early day2 vs late day2 at median attack ts)",
    },
    "lab4_cic_iot_2023": {
        "institution": "UNB CIC 105-device IoT testbed (Canada; shared org w/ CIC-IDS-2017)",
        "attack_types": "Recon-PortScan / Recon-OSScan vs BenignTraffic3",
        "split_rule": "capture_and_time_disjoint (PortScan+early benign vs OSScan+late benign)",
    },
    "lab5_cic_ids_2017": {
        "institution": "UNB CIC Enterprise testbed (Canada; shared org w/ CIC-IoT-2023)",
        "attack_types": "PortScan / DDoS vs Benign (Friday-WorkingHours)",
        "split_rule": "chronological_time_disjoint (early vs late half at median attack ts)",
    },
}

plt.rcParams.update({
    "font.family": "DejaVu Serif",
    "font.size": 9.2,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "grid.alpha": 0.25,
    "grid.linestyle": "--",
})
NAVY, TEAL, CORAL, AMBER, SLATE = "#1B365D", "#2A9D8F", "#C0392B", "#D97706", "#64748B"


def _canon_key(s, sp, d, dp, pr):
    a, b = (str(s), int(sp)), (str(d), int(dp))
    return (a, b, int(pr)) if a <= b else (b, a, int(pr))


def _sig_set(df: pd.DataFrame, cols: list[str]) -> set:
    return set(map(tuple, df[cols].to_numpy(dtype=np.float64)))


def _dedup_drop_conflicts(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    if len(df) == 0:
        return df
    g = df.groupby(cols, sort=False)["label"].nunique()
    ck = g[g > 1].index
    if len(ck) > 0:
        cset = set(ck) if isinstance(ck[0], tuple) else {(k,) for k in ck}
        keep = [tuple(r) not in cset for r in df[cols].to_numpy(dtype=np.float64)]
        df = df.loc[keep].copy()
    return df.drop_duplicates(subset=cols, keep="first").reset_index(drop=True)


def _cap_strat(df: pd.DataFrame, max_n: int, seed: int) -> pd.DataFrame:
    if len(df) <= max_n:
        return df.reset_index(drop=True)
    y = df["label"].to_numpy(dtype=int)
    if len(np.unique(y)) < 2 or np.bincount(y, minlength=2).min() < 2:
        return df.sample(n=max_n, random_state=seed).reset_index(drop=True)
    idx, _ = train_test_split(np.arange(len(df)), train_size=max_n, stratify=y, random_state=seed)
    return df.iloc[idx].reset_index(drop=True)


def make_session_pairs(lab: str, df: pd.DataFrame) -> list[tuple[str, pd.DataFrame, pd.DataFrame]]:
    if lab == "lab1_ctu_iot23":
        a = df[df["capture_id"] == "CTU-IoT-Malware-Capture-1-1"].copy()
        b = df[df["capture_id"] == "CTU-IoT-Malware-Capture-3-1"].copy()
        return [("cap1_to_cap3", a, b), ("cap3_to_cap1", b, a)]
    if lab == "lab2_farmflow":
        a = df[df["capture_id"].str.startswith("08_2022")].copy()
        b = df[df["capture_id"].str.startswith("09_2022")].copy()
        return [("08_to_09", a, b), ("09_to_08", b, a)]
    if lab == "lab3_dapt2020_asu":
        d1 = df[df["capture_id"] == "day1_edge_benign"].copy()
        d2 = df[df["capture_id"] == "day2_edge_recon"].copy()
        atk_ts = d2.loc[d2["label"] == 1, "ts_start"].to_numpy(dtype=np.float64)
        if len(atk_ts) < 20:
            return []
        tcut = float(np.median(atk_ts))
        early = pd.concat([d1, d2[d2["ts_start"] < tcut]], ignore_index=True)
        late = d2[d2["ts_start"] > tcut].copy()
        return [("early_to_late", early, late), ("late_to_early", late, early)]
    if lab == "lab4_cic_iot_2023":
        ps = df[df["capture_id"] == "Recon-PortScan"].copy()
        os_ = df[df["capture_id"] == "Recon-OSScan"].copy()
        ben = df[df["capture_id"] == "BenignTraffic3"].copy()
        if len(ben) < 40 or len(ps) < 20 or len(os_) < 20:
            return []
        tcut = float(np.median(ben["ts_start"].to_numpy(dtype=np.float64)))
        b1 = ben[ben["ts_start"] < tcut].copy()
        b2 = ben[ben["ts_start"] > tcut].copy()
        sa = pd.concat([ps, b1], ignore_index=True)
        sb = pd.concat([os_, b2], ignore_index=True)
        return [("portscan_to_osscan", sa, sb), ("osscan_to_portscan", sb, sa)]
    if lab == "lab5_cic_ids_2017":
        atk_ts = df.loc[df["label"] == 1, "ts_start"].to_numpy(dtype=np.float64)
        if len(atk_ts) < 20:
            return []
        tcut = float(np.median(atk_ts))
        early = df[df["ts_start"] < tcut].copy()
        late = df[df["ts_start"] > tcut].copy()
        return [("early_to_late", early, late), ("late_to_early", late, early)]
    raise ValueError(lab)


def build_tr_va_te(sess_tr: pd.DataFrame, sess_te: pd.DataFrame, dedup: bool, feat_cols: list[str], seed: int = 42):
    if len(sess_tr) < 40 or len(sess_te) < 40:
        return None
    if min(np.bincount(sess_tr["label"].to_numpy(dtype=int), minlength=2)) < 10:
        return None
    if min(np.bincount(sess_te["label"].to_numpy(dtype=int), minlength=2)) < 10:
        return None

    tr_src = sess_tr.copy()
    te_src = sess_te.copy()
    if dedup:
        tr_src = _dedup_drop_conflicts(tr_src, feat_cols)
        te_src = _dedup_drop_conflicts(te_src, feat_cols)
        sig_tr_all = _sig_set(tr_src, feat_cols)
        te_src = te_src[[tuple(r) not in sig_tr_all for r in te_src[feat_cols].to_numpy(dtype=np.float64)]].reset_index(drop=True)
    if len(tr_src) < 30 or len(te_src) < 20:
        return None
    if min(np.bincount(tr_src["label"].to_numpy(dtype=int), minlength=2)) < 10:
        return None
    if min(np.bincount(te_src["label"].to_numpy(dtype=int), minlength=2)) < 5:
        return None

    y_tr = tr_src["label"].to_numpy(dtype=int)
    itr, iva = train_test_split(np.arange(len(tr_src)), test_size=0.20, stratify=y_tr, random_state=seed)
    tr = _cap_strat(tr_src.iloc[itr], MAX_TRAIN, seed)
    va = _cap_strat(tr_src.iloc[iva], MAX_VAL, seed + 1)
    te = _cap_strat(te_src, MAX_TEST, seed + 2)
    if dedup:
        assert len(_sig_set(tr, feat_cols) & _sig_set(te, feat_cols)) == 0
        assert len(_sig_set(tr, feat_cols) & _sig_set(va, feat_cols)) == 0
    return tr, va, te


def fit_model(model: str, Xtr, ytr, Xva, yva, seed: int):
    if model == "logistic_regression":
        sc = StandardScaler()
        Xs = np.clip(sc.fit_transform(Xtr), -20, 20)
        clf = LogisticRegression(max_iter=500, class_weight="balanced", random_state=seed).fit(Xs, ytr)
        return (clf, sc)
    clf, _ = fit_unified_model(model, Xtr, ytr, Xva, yva, seed=seed)
    return clf


def pred_model(obj, model: str, Xte):
    if model == "logistic_regression":
        clf, sc = obj
        Xt = np.clip(sc.transform(Xte), -20, 20)
        pr = clf.predict_proba(Xt)[:, 1]
        return (pr >= 0.5).astype(int), pr, pr
    return predict_unified(obj, model, Xte)


def eval_pair_5seed(tr, va, te, model: str, feat_cols: list[str], seeds=SEEDS):
    Xtr = tr[feat_cols].to_numpy(dtype=np.float64)
    ytr = tr["label"].to_numpy(dtype=int)
    Xva = va[feat_cols].to_numpy(dtype=np.float64)
    yva = va["label"].to_numpy(dtype=int)
    Xte = te[feat_cols].to_numpy(dtype=np.float64)
    yte = te["label"].to_numpy(dtype=int)
    mccs, rocs, fprs, f1s = [], [], [], []
    for s in seeds:
        obj = fit_model(model, Xtr, ytr, Xva, yva, s)
        yp, ypr, raw = pred_model(obj, model, Xte)
        m = compute_classification_metrics(yte, yp, ypr, raw_score=raw)
        mccs.append(m["mcc"])
        if m["roc_auc"] is not None:
            rocs.append(m["roc_auc"])
        fprs.append(m["fpr"])
        f1s.append(m["f1"])
    return {
        "mcc_mean": float(np.mean(mccs)),
        "mcc_std": float(np.std(mccs)),
        "roc_mean": float(np.mean(rocs)) if rocs else np.nan,
        "fpr_mean": float(np.mean(fprs)),
        "f1_mean": float(np.mean(f1s)),
        "cat_fail": float(np.mean([(m_ < -0.10 or f_ > 0.35) for m_, f_ in zip(mccs, fprs)])),
    }


def boot_ci(vals, n_boot=2000, seed=42):
    arr = np.asarray(vals, dtype=np.float64)
    arr = arr[~np.isnan(arr)]
    if len(arr) < 2:
        v = float(arr[0]) if len(arr) else np.nan
        return v, v
    rng = np.random.default_rng(seed)
    bs = [float(np.mean(rng.choice(arr, size=len(arr), replace=True))) for _ in range(n_boot)]
    return float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--labs", nargs="+", default=list(SOURCE_META.keys()))
    args = ap.parse_args()
    t0 = time.time()

    dfs = {}
    avail_labs = []
    for lab in args.labs:
        ok = False
        for t in TOOLS:
            p = DATA_DIR / f"{lab}__{t}.parquet"
            if p.exists():
                d = pd.read_parquet(p)
                if len(d) > 0:
                    dfs[(lab, t)] = d
                    ok = True
        if ok:
            avail_labs.append(lab)
    print(f"Loaded {len(dfs)} widened Parquets across {len(avail_labs)} sources: {avail_labs}")

    inv_rows = []
    for lab in avail_labs:
        meta = SOURCE_META[lab]
        for t in TOOLS:
            if (lab, t) not in dfs:
                continue
            d = dfs[(lab, t)]
            vc = d["label"].value_counts().to_dict()
            u5 = len(d.drop_duplicates(subset=FEATURES_5_CORE))
            uw = len(d.drop_duplicates(subset=FEATURES_WIDENED))
            inv_rows.append({
                "source": lab,
                "institution": meta["institution"],
                "tool": t,
                "attack_types": meta["attack_types"],
                "split_rule": meta["split_rule"],
                "raw_flows": len(d),
                "raw_benign": int(vc.get(0, 0)),
                "raw_attack": int(vc.get(1, 0)),
                "attack_prev": round(float(d["label"].mean()), 4),
                "dedup_5core_flows": u5,
                "dedup_5core_removed_pct": round((1.0 - u5 / len(d)) * 100.0, 2),
                "dedup_widened_flows": uw,
                "dedup_widened_removed_pct": round((1.0 - uw / len(d)) * 100.0, 2),
            })
    pd.DataFrame(inv_rows).to_csv(OUT_DIR / "exp2_sources_inventory.csv", index=False)
    print("Saved exp2_sources_inventory.csv")

    sess_cache = {}
    for lab in avail_labs:
        for t in TOOLS:
            if (lab, t) in dfs:
                sess_cache[(lab, t)] = make_session_pairs(lab, dfs[(lab, t)])

    print("\n=== EXP 1 & EXP 2: STRICT CAPTURE/TIME-DISJOINT MATRIX ===")
    part1_labs = [l for l in ("lab1_ctu_iot23", "lab2_farmflow", "lab3_dapt2020_asu") if l in avail_labs]
    exp2_rows = []
    exp1_within_rows = []
    exp1_cross_rows = []
    split_sum_rows = []

    for mode in ("dedup", "all_rows"):
        dedup = (mode == "dedup")
        splits_ab = {}
        for lab in avail_labs:
            for t in TOOLS:
                if (lab, t) not in sess_cache:
                    continue
                for dir_name, sa, sb in sess_cache[(lab, t)]:
                    res = build_tr_va_te(sa, sb, dedup, FEATURES_5_CORE, seed=42)
                    if res is not None:
                        splits_ab[(lab, t, dir_name)] = res
                        tr, va, te = res
                        if lab in part1_labs:
                            split_sum_rows.append({
                                "mode": mode, "source": lab, "tool": t, "session_dir": dir_name,
                                "split_rule": SOURCE_META[lab]["split_rule"],
                                "n_train": len(tr), "n_val": len(va), "n_test": len(te),
                                "tr_prev": round(float(tr["label"].mean()), 4),
                                "te_prev": round(float(te["label"].mean()), 4),
                                "zero_session_overlap": True,
                            })

        for sl in avail_labs:
            for st in TOOLS:
                s_dirs = [k for k in splits_ab if k[0] == sl and k[1] == st]
                if not s_dirs:
                    continue
                sk = s_dirs[0]
                tr_s, va_s, _ = splits_ab[sk]
                for m in MODELS:
                    for dir_name, sa, sb in sess_cache[(sl, st)]:
                        if (sl, st, dir_name) not in splits_ab:
                            continue
                        tr_i, va_i, te_i = splits_ab[(sl, st, dir_name)]
                        r = eval_pair_5seed(tr_i, va_i, te_i, m, FEATURES_5_CORE)
                        row = {"mode": mode, "src_lab": sl, "src_tool": st, "tgt_lab": sl, "tgt_tool": st,
                               "category": "within_source_same_tool", "session_dir": dir_name, "model": m, **r}
                        exp2_rows.append(row)
                        if sl in part1_labs:
                            exp1_within_rows.append(row)
                    for tt in TOOLS:
                        if tt == st:
                            continue
                        for dir_name, sa, sb in sess_cache.get((sl, tt), []):
                            if (sl, tt, dir_name) not in splits_ab or (sl, st, dir_name) not in splits_ab:
                                continue
                            tr_i, va_i, _ = splits_ab[(sl, st, dir_name)]
                            _, _, te_t = splits_ab[(sl, tt, dir_name)]
                            r = eval_pair_5seed(tr_i, va_i, te_t, m, FEATURES_5_CORE)
                            row = {"mode": mode, "src_lab": sl, "src_tool": st, "tgt_lab": sl, "tgt_tool": tt,
                                   "category": "within_source_cross_tool", "session_dir": dir_name, "model": m, **r}
                            exp2_rows.append(row)
                            if sl in part1_labs:
                                exp1_within_rows.append(row)
                    for tl in avail_labs:
                        if tl == sl:
                            continue
                        t_dirs = [k for k in splits_ab if k[0] == tl and k[1] == st]
                        if t_dirs:
                            _, _, te_t = splits_ab[t_dirs[0]]
                            r = eval_pair_5seed(tr_s, va_s, te_t, m, FEATURES_5_CORE)
                            row = {"mode": mode, "src_lab": sl, "src_tool": st, "tgt_lab": tl, "tgt_tool": st,
                                   "category": "cross_source_same_tool", "session_dir": f"{sk[2]}->{t_dirs[0][2]}", "model": m, **r}
                            exp2_rows.append(row)
                            if sl in part1_labs and tl in part1_labs:
                                exp1_cross_rows.append(row)
        print(f"  Completed mode={mode}: total_rows={len(exp2_rows)}")

    pd.DataFrame(split_sum_rows).to_csv(OUT_DIR / "exp1_session_split_summary.csv", index=False)
    df_w = pd.DataFrame(exp1_within_rows)
    df_w.groupby(["mode", "src_lab", "category", "model"], as_index=False).agg(
        n=("mcc_mean", "count"), mcc_mean=("mcc_mean", "mean"), roc_mean=("roc_mean", "mean"),
        fpr_mean=("fpr_mean", "mean"), cat_fail=("cat_fail", "mean")
    ).to_csv(OUT_DIR / "exp1_within_source_by_source.csv", index=False)
    pd.DataFrame(exp1_cross_rows).to_csv(OUT_DIR / "exp1_cross_source_pairs.csv", index=False)
    pd.DataFrame(exp2_rows).to_csv(OUT_DIR / "exp2_5source_transfer_matrix.csv", index=False)

    df_e1 = pd.concat([df_w, pd.DataFrame(exp1_cross_rows)], ignore_index=True)
    fig, axes = plt.subplots(1, 2, figsize=(10.2, 4.1), sharey=True)
    cats = ["within_source_same_tool", "within_source_cross_tool", "cross_source_same_tool"]
    clbls = ["Within-Source\n(same tool)", "Within-Source\n(cross-tool)", "Cross-Source\n(same tool)"]
    x = np.arange(len(cats))
    for ax, md, title, col in [
        (axes[0], "dedup", "(a) Deduplicated (Strict Session-Disjoint)", NAVY),
        (axes[1], "all_rows", "(b) All Rows (Strict Session-Disjoint)", SLATE),
    ]:
        sub_m = df_e1[df_e1["mode"] == md]
        means, lo, hi, ns = [], [], [], []
        for c in cats:
            vals = sub_m[sub_m["category"] == c]["mcc_mean"].to_numpy()
            mu = float(np.mean(vals)) if len(vals) else 0.0
            a, b = boot_ci(vals)
            means.append(mu); lo.append(mu - a); hi.append(b - mu); ns.append(len(vals))
        ax.bar(x, means, 0.52, yerr=[lo, hi], capsize=4, color=[TEAL, AMBER, CORAL], alpha=0.92)
        ax.axhline(0, color="#222", lw=0.8)
        ax.set_xticks(x)
        ax.set_xticklabels([f"{clbls[i]}\n(n={ns[i]})" for i in range(3)], fontsize=8.2)
        ax.set_title(title, fontweight="bold", fontsize=9.8)
        for i, v in enumerate(means):
            ax.text(x[i], v + (hi[i] + 0.03 if v >= 0 else -lo[i] - 0.05), f"{v:+.3f}", ha="center", va="bottom" if v >= 0 else "top", fontsize=8.2, fontweight="bold")
    axes[0].set_ylabel("Mean MCC (95% bootstrap CI)")
    axes[0].set_ylim(-0.35, 1.0)
    fig.suptitle("Exp 1: Strict Capture/Time-Disjoint Transfer (3 Real Labs, 3 Tools × 5 Byte Configs)", fontweight="bold", fontsize=10.5)
    fig.tight_layout()
    fig.savefig(OUT_DIR / "fig_exp1_mcc_summary.png", dpi=300)
    plt.close(fig)
    print("Saved Exp 1 & Exp 2 CSVs + fig_exp1_mcc_summary.png")

    print("\n=== EXP 3: FEATURE-SHIFT & ALIGNMENT MECHANISM ANALYSIS ===")
    pairs_mech = [
        ("zeek_7_0_5_ip", "zeek_7_0_5_payload"),
        ("zeek_7_0_5_ip", "nfstream_6_6_0_ip"),
        ("zeek_7_0_5_ip", "nfstream_6_6_0_frame"),
        ("zeek_7_0_5_ip", "cicflowmeter_0_5_0"),
        ("nfstream_6_6_0_ip", "nfstream_6_6_0_frame"),
        ("nfstream_6_6_0_frame", "cicflowmeter_0_5_0"),
    ]
    mech_rows = []
    for lab in avail_labs:
        for t_src, t_tgt in pairs_mech:
            if (lab, t_src) not in dfs or (lab, t_tgt) not in dfs:
                continue
            sp_src = sess_cache[(lab, t_src)]
            sp_tgt = sess_cache[(lab, t_tgt)]
            if not sp_src or not sp_tgt:
                continue
            dname, sa_s, sb_s = sp_src[0]
            _, _, sb_t = sp_tgt[0]
            def _uniq_ck(df):
                d = df.copy()
                d["_ck"] = [_canon_key(s, sp, t, dp, pr) for s, sp, t, dp, pr in zip(d["src_ip"], d["src_port"], d["dst_ip"], d["dst_port"], d["proto"])]
                vc = d["_ck"].value_counts()
                return d[d["_ck"].isin(vc[vc == 1].index)].set_index("_ck")
            ms = _uniq_ck(sb_s)
            mt = _uniq_ck(sb_t)
            common = ms.index.intersection(mt.index)
            if len(common) < 100:
                continue
            if len(common) > 10000:
                common = common[:10000]
            ms = ms.loc[common]; mt = mt.loc[common]
            ys_te = mt["label"].to_numpy(dtype=int)
            if len(np.unique(ys_te)) < 2 or np.bincount(ys_te, minlength=2).min() < 10:
                continue
            tr_pack = build_tr_va_te(sa_s, sb_s, dedup=False, feat_cols=FEATURES_5_CORE, seed=42)
            if tr_pack is None:
                continue
            tr_df, va_df, _ = tr_pack
            Xtr = tr_df[FEATURES_5_CORE].to_numpy(dtype=np.float64)
            ytr = tr_df["label"].to_numpy(dtype=int)
            Xva = va_df[FEATURES_5_CORE].to_numpy(dtype=np.float64)
            yva = va_df["label"].to_numpy(dtype=int)
            X_s_m = ms[FEATURES_5_CORE].to_numpy(dtype=np.float64)
            X_t_m = mt[FEATURES_5_CORE].to_numpy(dtype=np.float64)

            clf_rf = fit_model("random_forest", Xtr, ytr, Xva, yva, 42)
            clf_xg = fit_model("xgboost", Xtr, ytr, Xva, yva, 42)
            def _mean_mcc(X):
                p1, _, _ = pred_model(clf_rf, "random_forest", X)
                p2, _, _ = pred_model(clf_xg, "xgboost", X)
                return 0.5 * (matthews_corrcoef(ys_te, p1) + matthews_corrcoef(ys_te, p2))
            mcc_aligned_all = _mean_mcc(X_s_m)
            mcc_unaligned = _mean_mcc(X_t_m)
            drop = mcc_aligned_all - mcc_unaligned

            for j, fn in enumerate(FEATURES_5_CORE):
                vs = X_s_m[:, j]; vt = X_t_m[:, j]
                med_s, med_t = float(np.median(vs)), float(np.median(vt))
                med_ratio = float((med_t + 1e-9) / (med_s + 1e-9))
                mean_shift = float(np.mean(vt) - np.mean(vs))
                ks = float(ks_2samp(vs, vt).statistic)
                ref = np.sort(vs)
                rs_e = np.searchsorted(ref, vs, side="right") / len(ref)
                rt_e = np.searchsorted(ref, vt, side="right") / len(ref)
                rw1 = float(wasserstein_distance(rs_e, rt_e))
                X_sub = X_t_m.copy()
                X_sub[:, j] = vs
                mcc_sub = _mean_mcc(X_sub)
                rec = mcc_sub - mcc_unaligned
                pct_rec = (rec / drop * 100.0) if abs(drop) > 0.01 else np.nan
                mech_rows.append({
                    "source": lab, "src_tool": t_src, "tgt_tool": t_tgt, "matched_1to1": len(common),
                    "feature": fn, "median_src": round(med_s, 6), "median_tgt": round(med_t, 6),
                    "median_ratio_tgt_over_src": round(med_ratio, 4),
                    "mean_shift_tgt_minus_src": round(mean_shift, 4),
                    "ks_stat": round(ks, 4), "rank_w1": round(rw1, 4),
                    "mcc_all_aligned": round(mcc_aligned_all, 4),
                    "mcc_unaligned": round(mcc_unaligned, 4),
                    "mcc_drop": round(drop, 4),
                    "mcc_after_aligning_feat": round(mcc_sub, 4),
                    "mcc_recovered": round(rec, 4),
                    "pct_drop_recovered": round(pct_rec, 1) if not np.isnan(pct_rec) else np.nan,
                })
    df_mech = pd.DataFrame(mech_rows)
    df_mech.to_csv(OUT_DIR / "exp3_feature_shift_mechanism.csv", index=False)

    if len(df_mech) > 0:
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.2, 4.0))
        g_m = df_mech.groupby("feature", as_index=False).agg(ks=("ks_stat", "mean"), w1=("rank_w1", "mean"), rec=("mcc_recovered", "mean"))
        g_m = g_m.sort_values("rec", ascending=False)
        xx = np.arange(len(g_m))
        fpretty = [f.replace("flow_", "").replace("_", "\n") for f in g_m["feature"]]
        ax1.bar(xx - 0.18, g_m["ks"], 0.35, color=NAVY, label="Mean KS stat")
        ax1.bar(xx + 0.18, g_m["w1"], 0.35, color=TEAL, label="Mean rank-W1")
        ax1.set_xticks(xx); ax1.set_xticklabels(fpretty, fontsize=8.3)
        ax1.set_ylabel("Shift Magnitude")
        ax1.set_title("(a) Mean Per-Feature Shift Across Tool Pairs", fontweight="bold", fontsize=9.8)
        ax1.legend(fontsize=8)
        ax2.bar(xx, g_m["rec"], 0.55, color=CORAL, alpha=0.9)
        ax2.axhline(0, color="#222", lw=0.8)
        ax2.set_xticks(xx); ax2.set_xticklabels(fpretty, fontsize=8.3)
        ax2.set_ylabel("Mean MCC Recovered (aligning 1 feature)")
        ax2.set_title("(b) Leave-One-Feature-Aligned Recovery (RF+XGB)", fontweight="bold", fontsize=9.8)
        for i, v in enumerate(g_m["rec"]):
            ax2.text(xx[i], v + (0.004 if v >= 0 else -0.008), f"{v:+.3f}", ha="center", va="bottom" if v >= 0 else "top", fontsize=7.8, fontweight="bold")
        fig.tight_layout()
        fig.savefig(OUT_DIR / "fig_exp3_mechanism.png", dpi=300)
        plt.close(fig)
    print(f"Saved exp3_feature_shift_mechanism.csv ({len(df_mech)} rows) + fig_exp3_mechanism.png")

    print("\n=== EXP 4: 5-CORE VS WIDENED (17 FEATURES) ===")
    e4_rows = []
    for mode in ("dedup", "all_rows"):
        dedup = (mode == "dedup")
        for lab in avail_labs:
            for t in TOOLS:
                if (lab, t) not in sess_cache:
                    continue
                for dir_name, sa, sb in sess_cache[(lab, t)]:
                    pack = build_tr_va_te(sa, sb, dedup, FEATURES_WIDENED, seed=42)
                    if pack is None:
                        continue
                    tr, va, te = pack
                    for m in MODELS:
                        r5 = eval_pair_5seed(tr, va, te, m, FEATURES_5_CORE)
                        rw = eval_pair_5seed(tr, va, te, m, FEATURES_WIDENED)
                        e4_rows.append({
                            "mode": mode, "src_lab": lab, "tgt_lab": lab, "tool": t,
                            "category": "within_source_same_tool", "session_dir": dir_name, "model": m,
                            "mcc_5core": round(r5["mcc_mean"], 4), "mcc_widened": round(rw["mcc_mean"], 4),
                            "delta_mcc_widened_minus_5core": round(rw["mcc_mean"] - r5["mcc_mean"], 4),
                            "roc_5core": round(r5["roc_mean"], 4), "roc_widened": round(rw["roc_mean"], 4),
                        })
        for t in ("zeek_7_0_5_ip", "nfstream_6_6_0_frame", "cicflowmeter_0_5_0"):
            for sl in avail_labs:
                if (sl, t) not in sess_cache or not sess_cache[(sl, t)]:
                    continue
                sp_s = build_tr_va_te(sess_cache[(sl, t)][0][1], sess_cache[(sl, t)][0][2], dedup, FEATURES_WIDENED, seed=42)
                if sp_s is None:
                    continue
                for tl in avail_labs:
                    if tl == sl or (tl, t) not in sess_cache or not sess_cache[(tl, t)]:
                        continue
                    sp_t = build_tr_va_te(sess_cache[(tl, t)][0][1], sess_cache[(tl, t)][0][2], dedup, FEATURES_WIDENED, seed=42)
                    if sp_t is None:
                        continue
                    for m in MODELS:
                        r5 = eval_pair_5seed(sp_s[0], sp_s[1], sp_t[2], m, FEATURES_5_CORE)
                        rw = eval_pair_5seed(sp_s[0], sp_s[1], sp_t[2], m, FEATURES_WIDENED)
                        e4_rows.append({
                            "mode": mode, "src_lab": sl, "tgt_lab": tl, "tool": t,
                            "category": "cross_source_same_tool", "session_dir": "cross", "model": m,
                            "mcc_5core": round(r5["mcc_mean"], 4), "mcc_widened": round(rw["mcc_mean"], 4),
                            "delta_mcc_widened_minus_5core": round(rw["mcc_mean"] - r5["mcc_mean"], 4),
                            "roc_5core": round(r5["roc_mean"], 4), "roc_widened": round(rw["roc_mean"], 4),
                        })
    pd.DataFrame(e4_rows).to_csv(OUT_DIR / "exp4_5core_vs_widened_mcc.csv", index=False)
    print(f"Saved exp4_5core_vs_widened_mcc.csv ({len(e4_rows)} rows)")

    print("\n=== EXP 5: RIGOROUS k-FLOW SWEEP & ZERO-ATTACK REGIME ===")
    ks = [5, 10, 20, 50, 100]
    rng = np.random.default_rng(42)
    cell_records = []
    for sl in avail_labs:
        for st in ("zeek_7_0_5_ip", "nfstream_6_6_0_frame", "cicflowmeter_0_5_0"):
            if (sl, st) not in sess_cache or not sess_cache[(sl, st)]:
                continue
            sp_s = build_tr_va_te(sess_cache[(sl, st)][0][1], sess_cache[(sl, st)][0][2], dedup=True, feat_cols=FEATURES_5_CORE, seed=42)
            if sp_s is None:
                continue
            tr_s, va_s, _ = sp_s
            Xtr = tr_s[FEATURES_5_CORE].to_numpy(dtype=np.float64)
            ytr = tr_s["label"].to_numpy(dtype=int)
            Xva = va_s[FEATURES_5_CORE].to_numpy(dtype=np.float64)
            yva = va_s["label"].to_numpy(dtype=int)
            for m in MODELS:
                obj = fit_model(m, Xtr, ytr, Xva, yva, 42)
                for tl in avail_labs:
                    for tt in TOOLS:
                        if sl == tl and st == tt:
                            continue
                        if (tl, tt) not in sess_cache:
                            continue
                        for dname, sa_t, sb_t in sess_cache[(tl, tt)]:
                            dl_de = build_tr_va_te(sa_t, sb_t, dedup=True, feat_cols=FEATURES_5_CORE, seed=42)
                            if dl_de is None:
                                continue
                            dl, _, de = dl_de
                            Xdl = dl[FEATURES_5_CORE].to_numpy(dtype=np.float64)
                            ydl = dl["label"].to_numpy(dtype=int)
                            Xde = de[FEATURES_5_CORE].to_numpy(dtype=np.float64)
                            yde = de["label"].to_numpy(dtype=int)
                            yp_dl, _, _ = pred_model(obj, m, Xdl)
                            yp_de, _, _ = pred_model(obj, m, Xde)
                            tm = compute_classification_metrics(yde, yp_de, yp_de.astype(float))
                            unsafe = int((tm["mcc"] < -0.10) or (tm["fpr"] > 0.35))
                            fail_type = (
                                "both" if (tm["mcc"] < -0.10 and tm["fpr"] > 0.35)
                                else ("fpr_only" if tm["fpr"] > 0.35 else ("mcc_only" if tm["mcc"] < -0.10 else "safe"))
                            )
                            neg_idx = np.where(ydl == 0)[0]
                            for k in ks:
                                if k > len(dl):
                                    continue
                                mix_hits = 0
                                for _ in range(20):
                                    ix = rng.choice(len(dl), size=k, replace=False)
                                    yk, pk = ydl[ix], yp_dl[ix]
                                    neg_k = pk[yk == 0]
                                    fpr_k = float(np.mean(neg_k)) if len(neg_k) else 0.0
                                    if len(np.unique(yk)) < 2:
                                        fl = (fpr_k > 0.35) if len(neg_k) else False
                                    else:
                                        fl = (float(matthews_corrcoef(yk, pk)) < -0.10) or (fpr_k > 0.35)
                                    mix_hits += int(fl)
                                zero_score = np.nan
                                if len(neg_idx) >= k:
                                    z_hits = 0
                                    for _ in range(20):
                                        ix = rng.choice(neg_idx, size=k, replace=False)
                                        fpr_k = float(np.mean(yp_dl[ix]))
                                        z_hits += int(fpr_k > 0.35)
                                    zero_score = z_hits / 20.0
                                cell_records.append({
                                    "src": f"{sl}__{st}", "tgt": f"{tl}__{tt}", "session_dir": dname,
                                    "model": m, "k": k, "unsafe": unsafe, "fail_type": fail_type,
                                    "true_mcc": round(tm["mcc"], 4), "true_fpr": round(tm["fpr"], 4),
                                    "mixed_score": mix_hits / 20.0, "zero_attack_score": zero_score,
                                })

    df_e5 = pd.DataFrame(cell_records)
    sweep_rows, zero_rows = [], []
    for k in ks:
        sk = df_e5[df_e5["k"] == k]
        ys = sk["unsafe"].to_numpy()
        ms_ = sk["mixed_score"].to_numpy()
        if len(np.unique(ys)) == 2:
            sweep_rows.append({
                "k": k, "n_cells": len(sk), "n_unsafe": int(ys.sum()), "n_safe": int(len(ys) - ys.sum()),
                "auroc": round(float(roc_auc_score(ys, ms_)), 4),
                "tpr_at_0.50": round(float(np.mean(ms_[ys == 1] >= 0.50)), 4),
                "fpr_at_0.50": round(float(np.mean(ms_[ys == 0] >= 0.50)), 4),
                "flagged_share_at_0.50": round(float(np.mean(ms_ >= 0.50)), 4),
                "tpr_fpr_only_fail": round(float(np.mean(sk[sk["fail_type"] == "fpr_only"]["mixed_score"] >= 0.50)), 4) if (sk["fail_type"] == "fpr_only").any() else np.nan,
                "tpr_mcc_only_fail": round(float(np.mean(sk[sk["fail_type"] == "mcc_only"]["mixed_score"] >= 0.50)), 4) if (sk["fail_type"] == "mcc_only").any() else np.nan,
            })
        sz = sk.dropna(subset=["zero_attack_score"])
        yz = sz["unsafe"].to_numpy()
        zs = sz["zero_attack_score"].to_numpy()
        if len(np.unique(yz)) == 2:
            zero_rows.append({
                "k": k, "n_cells": len(sz), "n_unsafe": int(yz.sum()), "n_safe": int(len(yz) - yz.sum()),
                "zero_attack_auroc": round(float(roc_auc_score(yz, zs)), 4),
                "zero_attack_tpr_at_0.50": round(float(np.mean(zs[yz == 1] >= 0.50)), 4),
                "zero_attack_false_flag_rate_at_0.50": round(float(np.mean(zs[yz == 0] >= 0.50)), 4),
                "zero_attack_flagged_share_at_0.50": round(float(np.mean(zs >= 0.50)), 4),
                "zero_attack_tpr_fpr_only_fail": round(float(np.mean(sz[sz["fail_type"] == "fpr_only"]["zero_attack_score"] >= 0.50)), 4) if (sz["fail_type"] == "fpr_only").any() else np.nan,
                "zero_attack_tpr_mcc_only_fail": round(float(np.mean(sz[sz["fail_type"] == "mcc_only"]["zero_attack_score"] >= 0.50)), 4) if (sz["fail_type"] == "mcc_only").any() else np.nan,
                "mixed_tpr_matched": round(float(np.mean(sz[sz["unsafe"] == 1]["mixed_score"] >= 0.50)), 4),
                "mixed_false_flag_matched": round(float(np.mean(sz[sz["unsafe"] == 0]["mixed_score"] >= 0.50)), 4),
            })
    df_sw = pd.DataFrame(sweep_rows)
    df_zr = pd.DataFrame(zero_rows)
    df_sw.to_csv(OUT_DIR / "exp5_kflow_sweep.csv", index=False)
    df_zr.to_csv(OUT_DIR / "exp5_zero_attack_regime.csv", index=False)

    if len(df_sw) > 0 and len(df_zr) > 0:
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.8, 3.9))
        ax1.plot(df_sw["k"], df_sw["auroc"], "-o", color=NAVY, lw=2, label="Mixed-class AUROC")
        ax1.plot(df_zr["k"], df_zr["zero_attack_auroc"], "--s", color=CORAL, lw=2, label="Zero-attack (benign-only) AUROC")
        ax1.axhline(0.5, color="#555", ls=":", lw=0.9)
        ax1.set_xlabel("Labelled Target Sample Size k (disjoint from eval)")
        ax1.set_ylabel("Failure-Detection AUROC")
        ax1.set_ylim(0.4, 1.0)
        ax1.set_title("(a) AUROC: Mixed-Class vs. Benign-Only", fontweight="bold", fontsize=9.8)
        ax1.legend(fontsize=8)

        ax2.plot(df_sw["k"], df_sw["tpr_at_0.50"], "-o", color=TEAL, lw=2, label="Mixed TPR (@≥0.50)")
        ax2.plot(df_sw["k"], df_sw["fpr_at_0.50"], ":o", color=TEAL, lw=1.6, label="Mixed FPR (@≥0.50)")
        ax2.plot(df_zr["k"], df_zr["zero_attack_tpr_at_0.50"], "--s", color=CORAL, lw=2, label="Zero-attack TPR (@≥0.50)")
        ax2.plot(df_zr["k"], df_zr["zero_attack_false_flag_rate_at_0.50"], ":s", color=CORAL, lw=1.6, label="Zero-attack FPR (@≥0.50)")
        ax2.set_xlabel("Labelled Target Sample Size k (disjoint from eval)")
        ax2.set_ylabel("Rate at Vote Threshold ≥ 0.50")
        ax2.set_ylim(0, 1.0)
        ax2.set_title("(b) Detection & False-Flag Rates", fontweight="bold", fontsize=9.8)
        ax2.legend(fontsize=7.6)
        fig.tight_layout()
        fig.savefig(OUT_DIR / "fig_exp5_kflow_curves.png", dpi=300)
        plt.close(fig)
    print(f"Saved exp5_kflow_sweep.csv, exp5_zero_attack_regime.csv, fig_exp5_kflow_curves.png in {time.time()-t0:.1f}s")


if __name__ == "__main__":
    main()
