#!/usr/bin/env bash
# H6c runner — 10 iterations per runtime, reusing the H6b config + source hashes.
# Writes only to ~/projects/hardware-smoke/evidence-h6c (harness refuses a non-empty dir).
set -u
BASE="$HOME/projects/hardware-smoke"
EVID="$BASE/evidence"
OUT="$BASE/evidence-h6c"
PROBE="/mnt/c/Users/krist/.gemini/antigravity-cli/brain/83ae86af-fa22-40b4-8329-447a428d9e96/scratch/h6c_repeat_probe.py"

B1=$(ls "$EVID"/H6B-stage1-py311-*.json 2>/dev/null | grep -v manifest | head -1)
B2=$(ls "$EVID"/H6B-stage2-py314-*.json 2>/dev/null | grep -v manifest | head -1)
if [ -z "$B1" ] || [ -z "$B2" ]; then
  echo "ERROR: H6b baseline artifact not found under $EVID"
  exit 3
fi
echo "B1=$B1"
echo "B2=$B2"
echo "OUT=$OUT"

"$HOME/ql-baseline/.venv/bin/python" "$PROBE" \
  --runtime stage1-py311 \
  --source-root "$HOME/ql-baseline" \
  --baseline-artifact "$B1" \
  --iterations 10 \
  --out-dir "$OUT"
R1=$?
echo "STAGE1_EXIT=$R1"

"$BASE/.venv/bin/python" "$PROBE" \
  --runtime stage2-py314 \
  --source-root "$BASE/h6b_isolated" \
  --baseline-artifact "$B2" \
  --iterations 10 \
  --out-dir "$OUT"
R2=$?
echo "STAGE2_EXIT=$R2"

echo "DONE stage1=$R1 stage2=$R2"