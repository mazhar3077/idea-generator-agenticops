#!/usr/bin/env bash
set -euo pipefail

BASELINE="${BASELINE_EVAL:-eval/results/full_eval_report.json}"
MIN_AGREEMENT="${EVAL_MIN_AGREEMENT:-0.70}"
CURRENT="/tmp/nightly_eval_report.json"

python -m jobs.evaluation.src.run_eval \
  --labelled eval/verdicts/labelled_ideas.jsonl \
  --out "$CURRENT" \
  --min-agreement "$MIN_AGREEMENT"

python - "$BASELINE" "$CURRENT" <<'PY'
import json
import sys
from pathlib import Path

base = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
curr = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))

b_agree = float(base["agreement"])
c_agree = float(curr["agreement"])
b_fgo = int(base["false_go_count"])
c_fgo = int(curr["false_go_count"])

print(f"Baseline agreement={b_agree} false_go={b_fgo}")
print(f"Current  agreement={c_agree} false_go={c_fgo}")

if c_agree < b_agree:
    raise SystemExit(f"Regression: agreement dropped from {b_agree} to {c_agree}")
if c_fgo > b_fgo:
    raise SystemExit(f"Regression: false_go_count rose from {b_fgo} to {c_fgo}")
if not all(curr.get("behaviour_checks", {}).values()):
    raise SystemExit(f"Regression: behaviour_checks failed: {curr.get('behaviour_checks')}")
print("Nightly eval check PASSED (no regression vs baseline).")
PY
