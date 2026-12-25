#!/usr/bin/env bash
# H6c portable wrapper — wraps the original h6c_repeat_probe.py from provenance/scripts/
# Preserves original hash; adds CLI args and explicit exit propagation.
# Usage: ./run_h6c_portable.sh [--source-root PATH] [--iterations N] [--baseline-artifact PATH]
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROBE="${SCRIPT_DIR}/../scripts/h6c_repeat_probe.py"

if [ ! -f "$PROBE" ]; then
  echo "ERROR: producer script not found: $PROBE"
  echo "Set PYTHONPATH or run from the repo root with provenance/scripts/h6c_repeat_probe.py present."
  exit 1
fi

# Accept --source-root and --iterations; fall back to defaults
SOURCE_ROOT=""
ITERATIONS=10
while [[ $# -gt 0 ]]; do
  case "$1" in
    --source-root) SOURCE_ROOT="$2"; shift 2 ;;
    --iterations)  ITERATIONS="$2"; shift 2 ;;
    *) shift ;;
  esac
done

VENV_PY="${SOURCE_ROOT:-}/.venv/bin/python"
if [ -z "$SOURCE_ROOT" ]; then
  # Default: look for ql-baseline venv
  if [ -d "$HOME/ql-baseline/.venv" ]; then
    VENV_PY="$HOME/ql-baseline/.venv/bin/python"
  else
    echo "ERROR: no source root specified and $HOME/ql-baseline/.venv not found"
    echo "Use --source-root PATH to specify the QuantumLab source root."
    exit 1
  fi
fi

# Run H6c stage 1 (Python 3.11) and stage 2 (Python 3.14)
"$VENV_PY" "$PROBE" \
  --runtime stage1-py311 \
  --source-root "${SOURCE_ROOT:-$HOME/ql-baseline}" \
  --iterations "$ITERATIONS" \
  --out-dir "$HOME/projects/hardware-smoke/evidence-h6c" \
  2>&1
R1=$?
echo "STAGE1_EXIT=$R1"

"$VENV_PY" "$PROBE" \
  --runtime stage2-py314 \
  --source-root "${SOURCE_ROOT:-$HOME/ql-baseline}" \
  --iterations "$ITERATIONS" \
  --out-dir "$HOME/projects/hardware-smoke/evidence-h6c" \
  2>&1
R2=$?
echo "STAGE2_EXIT=$R2"

# Explicit exit propagation
if [ "$R1" -ne 0 ] || [ "$R2" -ne 0 ]; then
  echo "H6c FAILED: stage1=$R1 stage2=$R2"
  exit 1
fi

echo "H6c PASSED"
exit 0