#!/usr/bin/env python3
"""Portable H7 runner — uses the repo-local probe (provenance/scripts/h7_reproduce_probe.py)
with explicit CLI args. Does NOT reference the Antigravity scratch folder or hardcode
/home/krist paths. Writes only to --out-dir (never overwrites frozen evidence).

Usage:
  python3 provenance/wrappers/run_h7_portable.py \
      --source-root /path/to/h7-src \
      --baseline-artifact /path/to/H6B-stage1-*.json \
      --runtime stage1-py311 --reps 3 --out-dir /tmp/h7-recompute

Note: H7 recomputation requires the H6b baseline artifact(s) for frozen
config/tolerances/hashes. Those artifacts are NOT present in this repo, so a full
recompute is BLOCKED unless the operator supplies them. This runner reports that
blocker honestly rather than substituting a stand-in.
"""
import argparse
import subprocess
import sys
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description="H7 portable runner")
    parser.add_argument("--source-root", required=True,
                        help="Fresh source root (must contain quantumlab/)")
    parser.add_argument("--baseline-artifact", required=True,
                        help="H6b baseline JSON for frozen config/tolerances/hashes")
    parser.add_argument("--runtime", required=True,
                        help="stage1-py311 or stage2-py314")
    parser.add_argument("--reps", type=int, default=3)
    parser.add_argument("--out-dir", required=True,
                        help="Output dir for recomputed artifacts (temp; never frozen evidence)")
    args = parser.parse_args()

    script_dir = Path(__file__).resolve().parent
    probe = script_dir.parent / "scripts" / "h7_reproduce_probe.py"
    if not probe.exists():
        print(f"ERROR: repo-local probe not found: {probe}")
        sys.exit(3)

    src = Path(args.source_root)
    if not (src / "quantumlab").exists():
        print(f"ERROR: source-root has no quantumlab/: {src}")
        sys.exit(3)

    base = Path(args.baseline_artifact)
    if not base.exists():
        print(f"ERROR: H6b baseline artifact not found: {base}")
        print("H7 recomputation is BLOCKED: the H6b baseline artifact (frozen "
              "config/tolerances/hashes) is not present in this repo. Supply it via "
              "--baseline-artifact to recompute; do not substitute a stand-in.")
        sys.exit(4)

    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)

    # Choose interpreter: prefer a venv python if present beside source-root, else sys.executable
    py = Path(sys.executable)
    venv_py = src / ".venv" / "bin" / "python"
    if venv_py.exists():
        py = venv_py

    cmd = [
        str(py), str(probe),
        "--runtime", args.runtime,
        "--source-root", str(src),
        "--baseline-artifact", str(base),
        "--reps", str(args.reps),
        "--out-dir", str(out),
    ]
    print("Running:", " ".join(cmd))
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.stdout:
        print(r.stdout[-2000:])
    if r.stderr:
        print(r.stderr[-2000:], file=sys.stderr)
    # Probe exits 0 on reproduction_ok, 2 on failure, 3/4 on setup errors
    if r.returncode == 0:
        print(f"H7 RECOMPUTE OK ({args.runtime})")
        sys.exit(0)
    elif r.returncode == 2:
        print(f"H7 RECOMPUTE FAILED ({args.runtime})", file=sys.stderr)
        sys.exit(2)
    else:
        print(f"H7 RECOMPUTE ERROR ({args.runtime}) exit={r.returncode}", file=sys.stderr)
        sys.exit(r.returncode or 5)


if __name__ == "__main__":
    main()