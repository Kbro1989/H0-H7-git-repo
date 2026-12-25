#!/usr/bin/env bash
# H7 runner — fresh clone source, existing environments, 3 independent repetitions per runtime.
set -u
BASE="$HOME/projects/hardware-smoke"
SRC="$HOME/h7-src"
OUT="$BASE/evidence-h7"
PROBE="/mnt/c/Users/krist/.gemini/antigravity-cli/brain/83ae86af-fa22-40b4-8329-447a428d9e96/scratch/h7_reproduce_probe.py"

B1=$(ls "$BASE"/evidence/H6B-stage1-py311-*.json 2>/dev/null | grep -v manifest | head -1)
B2=$(ls "$BASE"/evidence/H6B-stage2-py314-*.json 2>/dev/null | grep -v manifest | head -1)
if [ -z "$B1" ] || [ -z "$B2" ]; then
  echo "ERROR: H6b baseline artifact not found"
  exit 3
fi
if [ ! -d "$SRC/quantumlab" ]; then
  echo "ERROR: fresh source clone missing at $SRC"
  exit 3
fi
echo "B1=$B1"
echo "B2=$B2"
echo "SRC=$SRC"
echo "OUT=$OUT"

"$HOME/ql-baseline/.venv/bin/python" "$PROBE" \
  --runtime stage1-py311 \
  --source-root "$SRC" \
  --baseline-artifact "$B1" \
  --reps 3 \
  --out-dir "$OUT"
R1=$?
echo "STAGE1_EXIT=$R1"

"$BASE/.venv/bin/python" "$PROBE" \
  --runtime stage2-py314 \
  --source-root "$SRC" \
  --baseline-artifact "$B2" \
  --reps 3 \
  --out-dir "$OUT"
R2=$?
echo "STAGE2_EXIT=$R2"

echo "DONE stage1=$R1 stage2=$R2"