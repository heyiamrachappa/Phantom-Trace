#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$REPO_ROOT"

PYTHON_BIN="${PYTHON_BIN:-$REPO_ROOT/venv/bin/python}"
if [ ! -x "$PYTHON_BIN" ]; then
  PYTHON_BIN="$(command -v python3)"
fi

echo "=== PhantomTrace V12 Table & Figure Reproduction ==="
echo "Date (UTC): $(date -u +%Y-%m-%dT%H:%M:%SZ)"
echo "Commit: $(git rev-parse HEAD 2>/dev/null || echo 'non-git')"
echo "Python: $("$PYTHON_BIN" --version)"
"$PYTHON_BIN" -c "
import sys, numpy, pandas, scipy, sklearn, xgboost, matplotlib, pyarrow
print(f'numpy={numpy.__version__} pandas={pandas.__version__} scipy={scipy.__version__} '
      f'sklearn={sklearn.__version__} xgboost={xgboost.__version__} '
      f'matplotlib={matplotlib.__version__} pyarrow={pyarrow.__version__}')
"

if [ "${REEXTRACT_PCAPS:-0}" = "1" ]; then
  TOOLS_PY="${TOOLS_PY:-$REPO_ROOT/venv_tools/bin/python}"
  echo "--- Re-extracting all 5 sources with Zeek 7.0.5, NFStream 6.6.0, CICFlowMeter 0.5.0 ---"
  "$TOOLS_PY" -u experiments/v12_extract_widened.py \
    --labs lab1_ctu_iot23 lab2_farmflow lab3_dapt2020_asu lab4_cic_iot_2023 \
    --workers 4
  "$TOOLS_PY" -u experiments/v12_extract_widened.py \
    --labs lab5_cic_ids_2017 --skip-cfm
fi

if [ ! -d "$REPO_ROOT/data/mapped/v12_widened" ] || [ "$(ls -1 "$REPO_ROOT/data/mapped/v12_widened"/*.parquet 2>/dev/null | wc -l)" -lt 25 ]; then
  echo "ERROR: Expected 25 Parquets in data/mapped/v12_widened/. Run with REEXTRACT_PCAPS=1 after placing raw PCAPs." >&2
  exit 1
fi

echo "--- Running V12 Experiments 1-5 ---"
START_TS=$(date +%s)
"$PYTHON_BIN" -u experiments/v12_run_all.py
END_TS=$(date +%s)
echo "Elapsed seconds: $((END_TS - START_TS))"

echo "--- Verifying required outputs under results/v12_revision/ ---"
for f in \
  exp1_session_split_summary.csv \
  exp1_within_source_by_source.csv \
  exp1_cross_source_pairs.csv \
  fig_exp1_mcc_summary.png \
  exp2_sources_inventory.csv \
  exp2_5source_transfer_matrix.csv \
  exp3_feature_shift_mechanism.csv \
  fig_exp3_mechanism.png \
  exp4_widened_features_spec.md \
  exp4_5core_vs_widened_mcc.csv \
  exp5_kflow_sweep.csv \
  exp5_zero_attack_regime.csv \
  fig_exp5_kflow_curves.png
do
  test -s "$REPO_ROOT/results/v12_revision/$f"
  echo "  OK: results/v12_revision/$f ($(wc -c < "$REPO_ROOT/results/v12_revision/$f") bytes)"
done
echo "=== DONE ==="
