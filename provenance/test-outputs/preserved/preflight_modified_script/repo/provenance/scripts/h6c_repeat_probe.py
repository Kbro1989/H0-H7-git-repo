#!/usr/bin/env python3
"""
H6c — repeated solver execution and CUDA resource lifecycle probe.

Reuses the exact H6b configuration and source hashes (passed via --baseline-artifact).
Runs N consecutive iterations of the full H6b solver configuration, recording per-iteration
memory before/after each solver and after cleanup, sync/cleanup outcomes, exceptions, and
nvidia-smi snapshots. CuPy pool introspection is not available in 14.2.0 (no get_status /
get_memory_pool_summary), so accounting uses memGetInfo() plus allocated_memory()/
reserved_memory() when present, with explicit NA reasons otherwise.

Classification (documented thresholds, not assertions of exact VRAM return):
  stable_within_band     : post-cleanup used within RETAIN_BAND_MIB of iteration 1
  allocator_retention    : pre-cleanup grew beyond GROWTH_FLAG_MIB but post-cleanup returned
  unexplained_growth     : post-cleanup cumulative delta exceeded GROWTH_FLAG_MIB
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import sys
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path

PRODUCER_VERSION = "h6c-repeat-probe-1.0.0"
MIB = 1024 ** 2
GROWTH_FLAG_MIB = 16.0
RETAIN_BAND_MIB = 1.0


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def sha256_file(path: Path) -> str | None:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except Exception:
        return None


def cuda_ver_str(v: int) -> str:
    return f"{v // 1000}.{(v % 1000) // 10}"


def pkg_version(name: str) -> str | None:
    try:
        import importlib.metadata as im

        return im.version(name)
    except Exception:
        return None


def used_mib(cp) -> float:
    free, total = cp.cuda.runtime.memGetInfo()
    return round((int(total) - int(free)) / MIB, 3)


def mem_snapshot(cp) -> dict:
    free, total = cp.cuda.runtime.memGetInfo()
    out = {
        "free_bytes": int(free),
        "total_bytes": int(total),
        "used_mib": round((int(total) - int(free)) / MIB, 3),
        "allocated_mib": None,
        "reserved_mib": None,
        "allocator_fields_na_reason": None,
    }
    try:
        out["allocated_mib"] = round(cp.cuda.memory.allocated_memory() / MIB, 3)
    except Exception as exc:
        out["allocator_fields_na_reason"] = f"allocated_memory_unavailable:{type(exc).__name__}"
    try:
        out["reserved_mib"] = round(cp.cuda.memory.reserved_memory() / MIB, 3)
    except Exception as exc:
        out["allocator_fields_na_reason"] = (
            (out["allocator_fields_na_reason"] + ";" if out["allocator_fields_na_reason"] else "")
            + f"reserved_memory_unavailable:{type(exc).__name__}"
        )
    return out


def nvidia_smi_snapshot() -> dict:
    smi = "/usr/lib/wsl/lib/nvidia-smi"
    if not Path(smi).exists():
        return {"status": "UNAVAILABLE", "na_reason": "wsl_nvidia_smi_missing", "gpu": None, "compute_apps": []}
    out = {"status": "OK", "na_reason": None, "gpu": None, "compute_apps": []}
    try:
        r = subprocess_run(
            [smi, "--query-gpu=name,driver_version,memory.used,memory.total,memory.free,pstate,"
                  "utilization.gpu,temperature.gpu,power.draw",
             "--format=csv,noheader,nounits"],
            timeout=10,
        )
        if r.returncode == 0 and r.stdout.strip():
            parts = [p.strip() for p in r.stdout.strip().splitlines()[0].split(",")]
            if len(parts) >= 9:
                out["gpu"] = {
                    "name": parts[0],
                    "nvidia_driver_version": parts[1],
                    "memory_used_mib": _num(parts[2]),
                    "memory_total_mib": _num(parts[3]),
                    "memory_free_mib": _num(parts[4]),
                    "pstate": None if parts[5] in ("[N/A]", "[Not Supported]") else parts[5],
                    "utilization_gpu_pct": _num(parts[6]),
                    "temperature_c": _num(parts[7]),
                    "power_draw_w": None if parts[8] in ("[N/A]", "[Not Supported]") else parts[8],
                }
        else:
            out["status"] = "ERROR"
            out["na_reason"] = f"nvidia_smi_rc_{r.returncode}:{(r.stderr or '').strip()[:300]}"
    except Exception as exc:
        out["status"] = "ERROR"
        out["na_reason"] = f"{type(exc).__name__}:{exc}"
    try:
        rp = subprocess_run(
            [smi, "--query-compute-apps=pid,process_name,used_gpu_memory", "--format=csv,noheader,nounits"],
            timeout=10,
        )
        if rp.returncode == 0 and rp.stdout.strip():
            for ln in rp.stdout.strip().splitlines():
                p = [x.strip() for x in ln.split(",")]
                if len(p) >= 2:
                    mem = p[2] if len(p) > 2 else ""
                    out["compute_apps"].append(
                        {
                            "pid": int(p[0]) if p[0].isdigit() else p[0],
                            "process_name": p[1],
                            "used_gpu_memory_mib": _num(mem),
                            "used_gpu_memory_na_reason": mem if mem in ("", "[N/A]", "[Not Supported]") else None,
                        }
                    )
    except Exception:
        out["compute_apps_error"] = "unavailable"
    return out


def subprocess_run(argv, timeout=10):
    import subprocess

    return subprocess.run(argv, capture_output=True, text=True, timeout=timeout)


def _num(value: str):
    if value in ("", "[N/A]", "[Not Supported]", "N/A"):
        return None
    try:
        return float(value)
    except ValueError:
        return None


def compute_observables(wf, potential, fn_energy, fn_pos) -> dict:
    norm = float(wf.norm())
    pos = fn_pos(wf)
    pos_list = [float(x) for x in pos] if isinstance(pos, (tuple, list)) else [float(pos)]
    energy = float(fn_energy(wf, potential))
    return {"norm": norm, "position": pos_list, "energy": energy}


def write_json(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runtime", required=True)
    parser.add_argument("--source-root", required=True)
    parser.add_argument("--baseline-artifact", required=True)
    parser.add_argument("--iterations", type=int, default=10)
    parser.add_argument("--out-dir", required=True)
    args = parser.parse_args()

    out_dir = Path(args.out_dir).resolve()
    if out_dir.exists():
        clash = [p.name for p in out_dir.iterdir() if p.name.startswith(f"H6C-{args.runtime}-")]
        if clash:
            print(f"ERROR: {out_dir} already contains artifacts for runtime {args.runtime}; refusing to duplicate",
                  file=sys.stderr)
            return 4

    baseline_path = Path(args.baseline_artifact).resolve()
    baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
    params = baseline["parameters"]
    expected_hashes = baseline["source_identity"]["file_sha256"]
    producer_sha = sha256_file(Path(__file__).resolve())
    run_id = f"H6C-{args.runtime}-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}-{os.urandom(4).hex()}"

    out_dir.mkdir(parents=True, exist_ok=True)
    startup = {
        "schema": "wsl-h6c-startup-1.0",
        "run_id": run_id,
        "runtime": args.runtime,
        "producer": {"producer_path": str(Path(__file__).resolve()), "producer_sha256": producer_sha,
                     "producer_version": PRODUCER_VERSION},
        "baseline_h6b_artifact": {"path": str(baseline_path), "sha256": sha256_file(baseline_path)},
        "status": "ERROR",
        "na_reason": None,
        "started_ts_utc": utc_now(),
    }

    source_root = Path(args.source_root).resolve()
    if str(source_root) not in sys.path:
        sys.path.insert(0, str(source_root))

    key_files = [
        "quantumlab/solvers/split_operator.py",
        "quantumlab/solvers/split_step_3d_gpu.py",
        "quantumlab/solvers/split_step_3d.py",
        "quantumlab/solvers/backends.py",
        "quantumlab/core/grid.py",
        "quantumlab/core/wavefunction.py",
        "quantumlab/core/spectral.py",
        "quantumlab/potentials/barriers.py",
        "quantumlab/observables/expectation.py",
    ]
    source_hashes = {rel: sha256_file(source_root / rel) for rel in key_files}
    mismatch = {rel: (expected_hashes.get(rel), got) for rel, got in source_hashes.items()
                if rel in expected_hashes and expected_hashes.get(rel) != got}
    startup["source_identity"] = {
        "source_root": str(source_root),
        "declared_source_commit": baseline["source_identity"].get("declared_source_commit"),
        "file_sha256": source_hashes,
        "mismatches_vs_h6b": mismatch,
    }
    if mismatch:
        startup["na_reason"] = "source_hash_mismatch_vs_h6b"
        write_json(out_dir / f"{run_id}-startup-error.json", startup)
        print(json.dumps(startup, indent=2))
        return 3

    # imports (recorded individually, never skipped)
    record_imports: dict = {}
    cp = np = None
    try:
        import numpy as np_mod

        np = np_mod
        record_imports["numpy"] = {"status": "OK", "file": getattr(np, "__file__", None)}
    except Exception as exc:
        record_imports["numpy"] = {"status": "ERROR", "na_reason": f"{type(exc).__name__}: {exc}"}
    try:
        import cupy as cp_mod

        cp = cp_mod
        drv_i = int(cp.cuda.runtime.driverGetVersion())
        rt_i = int(cp.cuda.runtime.runtimeGetVersion())
        props = cp.cuda.runtime.getDeviceProperties(0)
        gname = props["name"]
        if isinstance(gname, (bytes, bytearray)):
            gname = gname.decode(errors="replace")
        record_imports["cupy"] = {
            "status": "OK",
            "version": cp.__version__,
            "driver_cuda_compatibility": cuda_ver_str(drv_i),
            "cuda_runtime_version": cuda_ver_str(rt_i),
            "gpu_identity": gname,
            "compute_capability": f"{props['major']}.{props['minor']}",
        }
    except Exception as exc:
        record_imports["cupy"] = {"status": "ERROR", "na_reason": f"{type(exc).__name__}: {exc}"}

    ql_mods = {}
    for mod_name in (
        "quantumlab.core.grid",
        "quantumlab.core.wavefunction",
        "quantumlab.potentials.barriers",
        "quantumlab.observables.expectation",
        "quantumlab.solvers.split_operator",
        "quantumlab.solvers.split_step_3d_gpu",
    ):
        try:
            mod = __import__(mod_name, fromlist=["*"])
            ql_mods[mod_name] = mod
            record_imports[mod_name] = {"status": "OK", "file": getattr(mod, "__file__", None)}
        except Exception as exc:
            record_imports[mod_name] = {"status": "ERROR", "na_reason": f"{type(exc).__name__}: {exc}"}

    required_ok = all(
        record_imports[m]["status"] == "OK"
        for m in (
            "numpy", "cupy", "quantumlab.core.grid", "quantumlab.core.wavefunction",
            "quantumlab.potentials.barriers", "quantumlab.observables.expectation",
            "quantumlab.solvers.split_operator", "quantumlab.solvers.split_step_3d_gpu",
        )
    )
    startup["imports"] = record_imports
    startup["environment"] = {
        "python_executable": sys.executable,
        "python_version": platform.python_version(),
        "in_venv": sys.prefix != sys.base_prefix,
        "packages": {p: pkg_version(p) for p in (
            "numpy", "scipy", "matplotlib", "pyyaml", "pytest", "cupy",
            "cupy-cuda12x", "cupy-cuda13x", "cuda-toolkit", "quantumlab")},
    }
    if not required_ok:
        startup["na_reason"] = "required_imports_failed"
        write_json(out_dir / f"{run_id}-startup-error.json", startup)
        print(json.dumps(startup, indent=2))
        return 2

    Grid3D = ql_mods["quantumlab.core.grid"].Grid3D
    WaveFunction3D = ql_mods["quantumlab.core.wavefunction"].WaveFunction3D
    Gaussian3DBarrier = ql_mods["quantumlab.potentials.barriers"].Gaussian3DBarrier
    exp_mod = ql_mods["quantumlab.observables.expectation"]
    total_energy_expectation = exp_mod.total_energy_expectation
    position_expectation = exp_mod.position_expectation
    SplitOperatorSolver = ql_mods["quantumlab.solvers.split_operator"].SplitOperatorSolver
    SplitStep3DGPU = ql_mods["quantumlab.solvers.split_step_3d_gpu"].SplitStep3DGPU
    cupy_avail = bool(getattr(ql_mods["quantumlab.solvers.split_step_3d_gpu"], "CUPY_AVAILABLE", False))

    n = params["grid"]["N"]
    lo, hi = params["grid"]["bounds"]
    grid = Grid3D(n, lo, hi, n, lo, hi, n, lo, hi)
    potential = Gaussian3DBarrier(V0=params["potential"]["V0"], width=params["potential"]["width"])
    ic = params["initial_condition"]
    wf0 = WaveFunction3D.gaussian(
        grid, x0=ic["x0"], y0=ic["y0"], z0=ic["z0"],
        k0_x=ic["k0_x"], k0_y=ic["k0_y"], k0_z=ic["k0_z"],
        sigma_x=ic["sigma_x"], sigma_y=ic["sigma_y"], sigma_z=ic["sigma_z"],
    )
    obs0 = compute_observables(wf0, potential, total_energy_expectation, position_expectation)
    config = {
        "grid": params["grid"],
        "potential": params["potential"],
        "initial_condition": params["initial_condition"],
        "dt": params["dt"],
        "steps": params["steps"],
    }
    config_hash = hashlib.sha256(
        json.dumps(config, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()

    startup["config"] = config
    startup["config_sha256"] = config_hash
    startup["tolerances"] = baseline.get("tolerances")
    startup["iterations_planned"] = args.iterations
    startup["cupy_avail_flag"] = cupy_avail
    startup["initial_observables"] = obs0
    startup["memory_start"] = mem_snapshot(cp) if cp is not None else None
    startup["nvidia_smi_start"] = nvidia_smi_snapshot()
    write_json(out_dir / f"{run_id}-startup.json", startup)

    iterations = []
    cleanup_failures = 0
    sync_failures = 0
    solver_errors = 0
    for i in range(1, args.iterations + 1):
        rec = {
            "schema": "wsl-h6c-iteration-1.0",
            "run_id": run_id,
            "runtime": args.runtime,
            "iteration": i,
            "iterations_planned": args.iterations,
            "producer": {"producer_path": str(Path(__file__).resolve()), "producer_sha256": producer_sha,
                        "producer_version": PRODUCER_VERSION},
            "source_identity": {
                "source_root": str(source_root),
                "declared_source_commit": baseline["source_identity"].get("declared_source_commit"),
                "file_sha256": source_hashes,
            },
            "config_sha256": config_hash,
            "started_ts_utc": utc_now(),
            "memory": {},
            "solvers": {},
            "sync": {},
            "cleanup": {},
            "nvidia_smi": {},
            "status": "ERROR",
            "na_reason": None,
            "traceback": None,
        }
        try:
            rec["memory"]["pre"] = mem_snapshot(cp) if cp is not None else None
            rec["nvidia_smi"]["pre"] = nvidia_smi_snapshot()

            def run_solver(label, execute, use_gpu):
                nonlocal sync_failures, solver_errors
                entry = {"status": "ERROR", "na_reason": None}
                t_s = time.monotonic()
                try:
                    wf = execute()
                    if use_gpu:
                        try:
                            cp.cuda.Stream.null.synchronize()
                            rec["sync"][label] = {"status": "OK"}
                        except Exception as exc:
                            rec["sync"][label] = {"status": "ERROR", "na_reason": f"{type(exc).__name__}: {exc}"}
                            sync_failures += 1
                    obs = compute_observables(wf, potential, total_energy_expectation, position_expectation)
                    entry.update({
                        "status": "OK",
                        "duration_ms": round((time.monotonic() - t_s) * 1000, 3),
                        "observables": obs,
                        "norm_abs_error_from_1": abs(obs["norm"] - 1.0),
                        "energy_rel_drift": abs(obs["energy"] - obs0["energy"]) / abs(obs0["energy"]),
                    })
                    del wf
                except Exception as exc:
                    solver_errors += 1
                    entry["na_reason"] = f"{type(exc).__name__}: {exc}"
                    entry["traceback"] = traceback.format_exc()
                rec["solvers"][label] = entry
                return entry

            # CPU reference (numpy/scipy) — no GPU transfer expected
            run_solver("split_operator_cpu", lambda: SplitOperatorSolver(grid, potential, dt=params["dt"], backend="numpy").evolve(wf0.copy(), params["steps"]), False)
            rec["memory"]["after_sop_cpu"] = mem_snapshot(cp) if cp is not None else None
            # GPU SplitOperatorSolver
            run_solver("split_operator_gpu", lambda: SplitOperatorSolver(grid, potential, dt=params["dt"], backend="cupy").evolve(wf0.copy(), params["steps"]), True)
            rec["memory"]["after_sop_gpu"] = mem_snapshot(cp) if cp is not None else None
            # GPU SplitStep3DGPU (step_sequence resident)
            run_solver("split_step_3d_gpu", lambda: SplitStep3DGPU(grid, potential, dt=params["dt"]).step_sequence(wf0.copy(), steps=params["steps"]), True)
            rec["memory"]["peak"] = mem_snapshot(cp) if cp is not None else None
            rec["nvidia_smi"]["peak"] = nvidia_smi_snapshot()

            # cleanup: release pool blocks, synchronize
            try:
                cp.get_default_memory_pool().free_all_blocks()
                rec["cleanup"]["free_all_blocks"] = {"status": "OK"}
            except Exception as exc:
                rec["cleanup"]["free_all_blocks"] = {"status": "ERROR", "na_reason": f"{type(exc).__name__}: {exc}"}
                cleanup_failures += 1
            try:
                cp.cuda.Stream.null.synchronize()
                rec["cleanup"]["synchronize"] = {"status": "OK"}
            except Exception as exc:
                rec["cleanup"]["synchronize"] = {"status": "ERROR", "na_reason": f"{type(exc).__name__}: {exc}"}
                sync_failures += 1
            rec["memory"]["post_cleanup"] = mem_snapshot(cp) if cp is not None else None
            rec["nvidia_smi"]["post_cleanup"] = nvidia_smi_snapshot()

            ok = all(s.get("status") == "OK" for s in rec["solvers"].values())
            rec["status"] = "OK" if ok else "ERROR"
            if not ok:
                rec["na_reason"] = "solver_error"
        except Exception as exc:
            rec["na_reason"] = f"{type(exc).__name__}: {exc}"
            rec["traceback"] = traceback.format_exc()
        finally:
            rec["ended_ts_utc"] = utc_now()
            rec["duration_ms"] = None
            iterations.append(rec)
            write_json(out_dir / f"{run_id}-iter-{i:02d}.json", rec)

    post_series = [it["memory"].get("post_cleanup", {}).get("used_mib") for it in iterations]
    pre_series = [it["memory"].get("peak", {}).get("used_mib") for it in iterations]
    valid_post = [x for x in post_series if isinstance(x, (int, float))]
    valid_pre = [x for x in pre_series if isinstance(x, (int, float))]
    baseline_used = valid_post[0] if valid_post else None
    deltas = [round(x - baseline_used, 3) for x in valid_post] if baseline_used is not None else []
    peak_used = max(valid_pre) if valid_pre else None
    peak_iter = (valid_pre.index(peak_used) + 1) if peak_used is not None and valid_pre else None
    unexplained = any(d > GROWTH_FLAG_MIB for d in deltas[1:])
    retained = any(
        isinstance(pre, (int, float)) and pre > baseline_used + GROWTH_FLAG_MIB
        and isinstance(post, (int, float)) and abs(post - baseline_used) <= RETAIN_BAND_MIB
        for pre, post in zip(pre_series, post_series)
    )
    if unexplained:
        classification = "unexplained_growth"
    elif retained:
        classification = "allocator_retention"
    else:
        classification = "stable_within_band"
    summary = {
        "schema": "wsl-h6c-summary-1.0",
        "run_id": run_id,
        "runtime": args.runtime,
        "producer": {"producer_path": str(Path(__file__).resolve()), "producer_sha256": producer_sha,
                    "producer_version": PRODUCER_VERSION},
        "baseline_h6b_artifact": {"path": str(baseline_path), "sha256": sha256_file(baseline_path)},
        "source_identity": {
            "source_root": str(source_root),
            "declared_source_commit": baseline["source_identity"].get("declared_source_commit"),
            "file_sha256": source_hashes,
            "mismatches_vs_h6b": {},
        },
        "config_sha256": config_hash,
        "iterations_planned": args.iterations,
        "iterations_completed": len(iterations),
        "iterations_ok": sum(1 for it in iterations if it.get("status") == "OK"),
        "iterations_error": sum(1 for it in iterations if it.get("status") != "OK"),
        "solver_errors": solver_errors,
        "cleanup_failures": cleanup_failures,
        "sync_failures": sync_failures,
        "memory": {
            "start": startup.get("memory_start"),
            "nvidia_smi_start": startup.get("nvidia_smi_start"),
            "post_cleanup_used_mib_series": post_series,
            "pre_cleanup_peak_used_mib_series": pre_series,
            "baseline_post_cleanup_used_mib_iter1": baseline_used,
            "cumulative_delta_mib_from_iter1": deltas,
            "max_pre_cleanup_used_mib": peak_used,
            "max_pre_cleanup_iteration": peak_iter,
            "classification": classification,
            "classification_thresholds": {
                "growth_flag_mib": GROWTH_FLAG_MIB,
                "retain_band_mib": RETAIN_BAND_MIB,
            },
            "vram_return_to_initial_required": False,
            "post_cleanup_within_1mib_of_first": bool(
                valid_post and all(abs(x - valid_post[0]) <= RETAIN_BAND_MIB for x in valid_post)
            ),
        },
        "nvidia_smi_end": nvidia_smi_snapshot(),
        "scope_note": (
            "Repeated execution of the H6b configuration only: SplitOperatorSolver (numpy/cupy) and "
            "SplitStep3DGPU on Grid3D/Gaussian3DBarrier, 10 iterations. Does NOT validate all "
            "QuantumLab solvers, visualization, stationary, or uncontended performance. "
            "CuPy 14.2.0 exposes no pool status API; accounting uses memGetInfo plus "
            "allocated_memory/reserved_memory when available."
        ),
        "ended_ts_utc": utc_now(),
    }
    write_json(out_dir / f"{run_id}-summary.json", summary)
    print(f"RUNTIME_SUMMARY={out_dir / f'{run_id}-summary.json'}")
    print(json.dumps({
        "runtime": summary["runtime"],
        "iterations_planned": summary["iterations_planned"],
        "iterations_completed": summary["iterations_completed"],
        "iterations_ok": summary["iterations_ok"],
        "iterations_error": summary["iterations_error"],
        "solver_errors": summary["solver_errors"],
        "cleanup_failures": summary["cleanup_failures"],
        "sync_failures": summary["sync_failures"],
        "classification": summary["memory"]["classification"],
    }, indent=2))
    return 0 if summary["iterations_error"] == 0 else 2


if __name__ == "__main__":
    sys.exit(main())
# tampered for test
