#!/usr/bin/env bash
# Run from an isolated checkout with its verified 02L snapshot available beside it.
set -eu
cd "$(dirname "$0")/../.."
export PYTHONPATH=.:upgrade_tasks/evidence_02l PYTHONDONTWRITEBYTECODE=1 PLAYWRIGHT_BROWSERS_PATH=/workspace/.vendor-scrapper/browsers
py=/workspace/.vendor-scrapper/venv/bin/python
e=upgrade_tasks/evidence_02m
"$py" "$e/ownership.py" >"$e/ownership.log"
for mode in browser renderer before during detail double hang heartbeat budget restriction coordinator storage link-tx link-after lock callback repairhang term config terminal pagebudget browserbudget fence fence-link dual; do
    "$py" "$e/exercise.py" "$mode" >"$e/$mode.jsonl" 2>"$e/$mode.err"
done
"$py" "$e/reap_test.py" "$py" -m unittest discover -s tests -v >"$e/regression-final.log" 2>&1
"$py" "$e/regression_l.py" >"$e/regression-l-final.log" 2>&1
"$py" upgrade_tasks/evidence_02l/extras.py >"$e/extras.log" 2>&1
"$py" "$e/scale.py" >"$e/scale-final.json" 2>"$e/scale-final.err"
"$py" "$e/verify.py" >"$e/integrity.json"
"$py" "$e/exercise.py" bench >"$e/benchmark-release.jsonl"
"$py" "$e/summary.py" >"$e/paired-summary.log"
"$py" "$e/audit.py" >"$e/audit.log"
