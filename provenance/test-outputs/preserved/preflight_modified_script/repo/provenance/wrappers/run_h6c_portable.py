#!/usr/bin/env python3
"""Portable H6c runner — wraps the original h6c_repeat_probe.py from provenance/scripts/
Preserves original hash; adds CLI args and explicit exit propagation.

Replaces the shell wrapper (run_h6c_portable.sh) with pure Python for reproducibility.

Usage: python3 provenance/wrappers/run_h6c_portable.py [--source-root PATH] [--iterations N]
"""
import argparse
import os
import subprocess
import sys
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description="H6c portable runner")
    parser.add_argument("--source-root", default=None,
                        help="QuantumLab source root (default: ~/ql-baseline)")
    parser.add_argument("--iterations", type=int, default=10,
                        help="Number of iterations (default: 10)")
    parser.add_argument("--out-dir", default=None,
                        help="Output directory (default: ~/projects/hardware-smoke/evidence-h6c)")
    args = parser.parse_args()

    script_dir = Path(__file__).resolve().parent
    probe = script_dir.parent / "scripts" / "h6c_repeat_probe.py"

    if not probe.exists():
        print(f"ERROR: producer script not found: {probe}")
        print("Set PYTHONPATH or run from the repo root with provenance/scripts/h6c_repeat_probe.py present.")
        sys.exit(1)

    source_root = args.source_root
    if source_root is None:
        candidate = Path.home() / "ql-baseline"
        if candidate.exists():
            source_root = str(candidate)
        else:
            print("ERROR: no source root specified and ~/ql-baseline not found")
            print("Use --source-root PATH to specify the QuantumLab source root.")
            sys.exit(1)

    out_dir = args.out_dir or str(Path.home() / "projects" / "hardware-smoke" / "evidence-h6c")
    Path(out_dir).mkdir(parents=True, exist_ok=True)

    venv_python = Path(source_root) / ".venv" / "bin" / "python"
    if not venv_python.exists():
        # Fall back to system python3 if no venv
        venv_python = Path(sys.executable)

    results = []
    for stage, runtime in [("stage1", "stage1-py311"), ("stage2", "stage2-py314")]:
        cmd = [
            str(venv_python), str(probe),
            "--runtime", runtime,
            "--source-root", source_root,
            "--iterations", str(args.iterations),
            "--out-dir", out_dir,
        ]
        print(f"Running {stage} ({runtime})...")
        r = subprocess.run(cmd, capture_output=True, text=True)
        results.append((stage, r.returncode))
        print(f"  {stage} exit: {r.returncode}")
        if r.stdout:
            print(r.stdout[-500:])
        if r.stderr:
            print(r.stderr[-500:], file=sys.stderr)

    # Explicit exit propagation
    failed = [s for s, rc in results if rc != 0]
    if failed:
        print(f"H6c FAILED: {', '.join(failed)}")
        sys.exit(1)

    print("H6c PASSED")
    sys.exit(0)


if __name__ == "__main__":
    main()