#!/usr/bin/env python3
"""Run Friedman omnibus tests and Bonferroni-corrected Wilcoxon post-hoc tests (Table 9)."""

from itertools import combinations
import json
import sys
from pathlib import Path
import numpy as np
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.models import MODELS

RESULTS_DIR = ROOT / "results"
MAIN_SUMMARY = RESULTS_DIR / "metrics" / "main_summary.json"
STRATEGIES = ["unsw_to_cic", "cic_to_unsw", "time_wise", "pcap_wise", "host_wise"]
KEY_METRICS = ["accuracy", "f1", "mcc", "roc_auc", "pr_auc"]


class NpEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, np.integer):
            return int(obj)
        if isinstance(obj, np.floating):
            return float(obj)
        if isinstance(obj, np.bool_):
            return bool(obj)
        return super().default(obj)


def main() -> None:
    if not MAIN_SUMMARY.exists():
        raise FileNotFoundError(f"Run 01_main_benchmark.py first; missing {MAIN_SUMMARY}")
    with open(MAIN_SUMMARY) as f:
        summary = json.load(f)["results"]

    results = {}
    for strat in STRATEGIES:
        results[strat] = {}
        strat_data = summary[strat]["11_features"]
        model_names = [m for m in MODELS if m in strat_data]

        for metric in KEY_METRICS:
            vectors = [strat_data[m][metric]["values"] for m in model_names if metric in strat_data[m]]
            if len(vectors) < 3:
                results[strat][metric] = {"note": "Too few models"}
                continue

            # Check if all model vectors are identical across treatments (e.g. host_wise F1/MCC)
            if all(np.allclose(vectors[0], v) for v in vectors[1:]):
                friedman = {"statistic": None, "p_value": None, "significant_005": False, "note": "identical outputs"}
            else:
                stat, p_val = stats.friedmanchisquare(*vectors)
                friedman = {
                    "statistic": round(float(stat), 4),
                    "p_value": round(float(p_val), 6),
                    "significant_005": bool(p_val < 0.05),
                    "models_compared": model_names,
                }

            posthoc = {}
            n_comp = len(list(combinations(range(len(model_names)), 2)))
            for i, j in combinations(range(len(model_names)), 2):
                pair = f"{model_names[i]} vs {model_names[j]}"
                diff = np.array(vectors[i]) - np.array(vectors[j])
                if np.allclose(diff, 0.0):
                    posthoc[pair] = {"statistic": 0.0, "p_value_raw": 1.0, "p_value_bonferroni": 1.0, "significant_005": False}
                else:
                    w_stat, w_p = stats.wilcoxon(vectors[i], vectors[j])
                    adj_p = min(float(w_p) * n_comp, 1.0)
                    posthoc[pair] = {
                        "statistic": round(float(w_stat), 4),
                        "p_value_raw": round(float(w_p), 6),
                        "p_value_bonferroni": round(adj_p, 6),
                        "significant_005": bool(adj_p < 0.05),
                    }

            results[strat][metric] = {"friedman": friedman, "wilcoxon_posthoc": posthoc}

    out_path = RESULTS_DIR / "metrics" / "statistical_tests.json"
    with open(out_path, "w") as f:
        json.dump(results, f, indent=2, cls=NpEncoder)
    print(f"Saved statistical tests -> {out_path}")
    for strat in STRATEGIES:
        f1_fr = results[strat]["f1"]["friedman"]
        mcc_fr = results[strat]["mcc"]["friedman"]
        roc_fr = results[strat]["roc_auc"]["friedman"]
        print(f"  {strat:<12}: F1 chi2={f1_fr['statistic']} (p={f1_fr['p_value']}) | MCC chi2={mcc_fr['statistic']} (p={mcc_fr['p_value']}) | ROC chi2={roc_fr['statistic']} (p={roc_fr['p_value']})")


if __name__ == "__main__":
    main()
