#!/usr/bin/env python3
"""
H7 — independent reproduction probe.

Fresh source checkout via --source-root. The H6b artifact is read only for the frozen
configuration, tolerances, and recorded source hashes; it is never executed by this probe
and its JSON is never modified. This is a new producer with its own comparison logic.

Reproduction checks (per runtime):
  - every repetition completes with all three solver paths OK
  - CPU vs GPU agreement for SplitOperatorSolver and SplitStep3DGPU within the H6b tolerances
  - no unexplained memory growth: cumulative delta <= 16 MiB and deltas stabilize
    (a one-time allocator/workspace step that then flatlines is retention, not a leak)
  - source commit and hashes match the frozen bf2d342 identity
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import subprocess
import sys
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path

PRODUCER_VERSION = "h7-reproduce-probe-1.0.0"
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


def _num(value: str):
    if value in ("", "[N/A]", "[Not Supported]", "N/A"):
        return None
    try:
        return float(value)
    except ValueError:
        return None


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
        r = subprocess.run(
            [smi, "--query-gpu=name,driver_version,memory.used,memory.total,memory.free,pstate,"
                  "utilization.gpu,temperature.gpu,power.draw",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=10,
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
        rp = subprocess.run(
            [smi, "--query-compute-apps=pid,process_name,used_gpu_memory", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=10,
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


def compute_observables(wf, potential, fn_energy, fn_pos) -> dict:
    norm = float(wf.norm())
    pos = fn_pos(wf)
    pos_list = [float(x) for x in pos] if isinstance(pos, (tuple, list)) else [float(pos)]
    energy = float(fn_energy(wf, potential))
    return {"norm": norm, "position": pos_list, "energy": energy}


def compare(ref_wf, ref_obs, cand_wf, cand_obs, tol) -> dict:
    import numpy as np

    norm_diff = abs(cand_obs["norm"] - ref_obs["norm"])
    pos_diffs = [abs(a - b) for a, b in zip(cand_obs["position"], ref_obs["position"])]
    pos_max = max(pos_diffs) if pos_diffs else 0.0
    energy_diff = abs(cand_obs["energy"] - ref_obs["energy"])
    psi_max = float(np.max(np.abs(cand_wf.psi - ref_wf.psi)))
    psi_ok = bool(np.allclose(cand_wf.psi, ref_wf.psi, rtol=tol["psi_rtol"], atol=tol["psi_atol"]))
    ok = (
        norm_diff <= tol["norm_abs"]
        and pos_max <= tol["position_abs"]
        and energy_diff <= tol["energy_abs"]
        and psi_ok
    )
    return {
        "status": "OK" if ok else "ERROR",
        "na_reason": None if ok else "numerical_tolerance_exceeded",
        "norm_abs_diff": norm_diff,
        "position_abs_diffs": pos_diffs,
        "position_max_abs_diff": pos_max,
        "energy_abs_diff": energy_diff,
        "psi_max_abs_diff": psi_max,
        "psi_allclose_within_tol": psi_ok,
        "norm_ok": norm_diff <= tol["norm_abs"],
        "position_ok": pos_max <= tol["position_abs"],
        "energy_ok": energy_diff <= tol["energy_abs"],
    }


def write_json(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runtime", required=True)
    parser.add_argument("--source-root", required=True)
    parser.add_argument("--baseline-artifact", required=True, help="H6b artifact used for frozen config/tolerances/hashes only")
    parser.add_argument("--reps", type=int, default=3)
    parser.add_argument("--out-dir", required=True)
    args = parser.parse_args()

    out_dir = Path(args.out_dir).resolve()
    if out_dir.exists():
        clash = [p.name for p in out_dir.iterdir() if p.name.startswith(f"H7-{args.runtime}-")]
        if clash:
            print(f"ERROR: {out_dir} already contains artifacts for runtime {args.runtime}; refusing to duplicate",
                  file=sys.stderr)
            return 4

    baseline_path = Path(args.baseline_artifact).resolve()
    baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
    params = baseline["parameters"]
    expected_hashes = baseline["source_identity"]["file_sha256"]
    tolerances = baseline["tolerances"]
    producer_sha = sha256_file(Path(__file__).resolve())
    run_id = f"H7-{args.runtime}-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}-{os.urandom(4).hex()}"

    out_dir.mkdir(parents=True, exist_ok=True)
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

    git_head = None
    git_dir = source_root / ".git"
    if git_dir.exists():
        try:
            git_head = subprocess.run(["git", "-C", str(source_root), "rev-parse", "HEAD"],
                                      capture_output=True, text=True, timeout=10).stdout.strip()
        except Exception:
            git_head = None

    startup = {
        "schema": "wsl-h7-startup-1.0",
        "run_id": run_id,
        "runtime": args.runtime,
        "producer": {"producer_path": str(Path(__file__).resolve()), "producer_sha256": producer_sha,
                     "producer_version": PRODUCER_VERSION},
        "baseline_h6b_artifact": {"path": str(baseline_path), "sha256": sha256_file(baseline_path)},
        "source_identity": {
            "source_root": str(source_root),
            "git_head": git_head,
            "declared_source_commit": baseline["source_identity"].get("declared_source_commit"),
            "file_sha256": source_hashes,
            "mismatches_vs_h6b": mismatch,
        },
        "status": "ERROR",
        "na_reason": None,
        "started_ts_utc": utc_now(),
        "reps_planned": args.reps,
    }

    if mismatch:
        startup["na_reason"] = "source_hash_mismatch_vs_h6b"
        write_json(out_dir / f"{run_id}-startup-error.json", startup)
        print(json.dumps(startup, indent=2))
        return 3
    if git_head and baseline["source_identity"].get("declared_source_commit") and git_head != baseline["source_identity"]["declared_source_commit"]:
        startup["na_reason"] = "source_commit_mismatch"
        write_json(out_dir / f"{run_id}-startup-error.json", startup)
        print(json.dumps(startup, indent=2))
        return 3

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
    startup["tolerances"] = tolerances
    startup["initial_observables"] = obs0
    startup["memory_start"] = mem_snapshot(cp) if cp is not None else None
    startup["nvidia_smi_start"] = nvidia_smi_snapshot()
    write_json(out_dir / f"{run_id}-startup.json", startup)

    reps = []
    comparison_failures = 0
    solver_failures = 0
    sync_failures = 0
    cleanup_failures = 0
    for rep in range(1, args.reps + 1):
        rec = {
            "schema": "wsl-h7-rep-1.0",
            "run_id": run_id,
            "runtime": args.runtime,
            "repetition": rep,
            "reps_planned": args.reps,
            "producer": {"producer_path": str(Path(__file__).resolve()), "producer_sha256": producer_sha,
                        "producer_version": PRODUCER_VERSION},
            "baseline_h6b_artifact": {"path": str(baseline_path), "sha256": sha256_file(baseline_path)},
            "source_identity": {
                "source_root": str(source_root),
                "git_head": git_head,
                "declared_source_commit": baseline["source_identity"].get("declared_source_commit"),
                "file_sha256": source_hashes,
            },
            "config_sha256": config_hash,
            "started_ts_utc": utc_now(),
            "memory": {},
            "solvers": {},
            "comparisons": {},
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

            wf_cpu = wf_sop = wf_3d = None
            try:
                t_s = time.monotonic()
                s_cpu = SplitOperatorSolver(grid, potential, dt=params["dt"], backend="numpy")
                wf_cpu = s_cpu.evolve(wf0.copy(), params["steps"])
                rec["solvers"]["split_operator_cpu"] = {
                    "status": "OK",
                    "backend_used": str(getattr(s_cpu, "backend", "numpy")),
                    "duration_ms": round((time.monotonic() - t_s) * 1000, 3),
                    "observables": compute_observables(wf_cpu, potential, total_energy_expectation, position_expectation),
                }
                rec["memory"]["after_sop_cpu"] = mem_snapshot(cp) if cp is not None else None
            except Exception as exc:
                solver_failures += 1
                rec["solvers"]["split_operator_cpu"] = {
                    "status": "ERROR", "na_reason": f"{type(exc).__name__}: {exc}", "traceback": traceback.format_exc(),
                }

            try:
                t_s = time.monotonic()
                s_gpu = SplitOperatorSolver(grid, potential, dt=params["dt"], backend="cupy")
                wf_sop = s_gpu.evolve(wf0.copy(), params["steps"])
                cp.cuda.Stream.null.synchronize()
                rec["sync"]["split_operator_gpu"] = {"status": "OK"}
                rec["solvers"]["split_operator_gpu"] = {
                    "status": "OK",
                    "backend_used": str(getattr(s_gpu, "backend", "unknown")),
                    "duration_ms": round((time.monotonic() - t_s) * 1000, 3),
                    "observables": compute_observables(wf_sop, potential, total_energy_expectation, position_expectation),
                }
                rec["memory"]["after_sop_gpu"] = mem_snapshot(cp) if cp is not None else None
            except Exception as exc:
                solver_failures += 1
                rec["solvers"]["split_operator_gpu"] = {
                    "status": "ERROR", "na_reason": f"{type(exc).__name__}: {exc}", "traceback": traceback.format_exc(),
                }

            try:
                t_s = time.monotonic()
                s_3d = SplitStep3DGPU(grid, potential, dt=params["dt"])
                wf_3d = s_3d.step_sequence(wf0.copy(), steps=params["steps"])
                cp.cuda.Stream.null.synchronize()
                rec["sync"]["split_step_3d_gpu"] = {"status": "OK"}
                rec["solvers"]["split_step_3d_gpu"] = {
                    "status": "OK",
                    "backend_used": str(getattr(s_3d, "backend", "cupy")),
                    "duration_ms": round((time.monotonic() - t_s) * 1000, 3),
                    "observables": compute_observables(wf_3d, potential, total_energy_expectation, position_expectation),
                }
                rec["memory"]["peak"] = mem_snapshot(cp) if cp is not None else None
            except Exception as exc:
                solver_failures += 1
                rec["solvers"]["split_step_3d_gpu"] = {
                    "status": "ERROR", "na_reason": f"{type(exc).__name__}: {exc}", "traceback": traceback.format_exc(),
                }
            rec["nvidia_smi"]["peak"] = nvidia_smi_snapshot()

            if wf_cpu is not None and wf_sop is not None:
                rec["comparisons"]["cpu_vs_split_operator_gpu"] = compare(
                    wf_cpu, rec["solvers"]["split_operator_cpu"]["observables"],
                    wf_sop, rec["solvers"]["split_operator_gpu"]["observables"], tolerances,
                )
                if rec["comparisons"]["cpu_vs_split_operator_gpu"]["status"] != "OK":
                    comparison_failures += 1
            if wf_cpu is not None and wf_3d is not None:
                rec["comparisons"]["cpu_vs_split_step_3d_gpu"] = compare(
                    wf_cpu, rec["solvers"]["split_operator_cpu"]["observables"],
                    wf_3d, rec["solvers"]["split_step_3d_gpu"]["observables"], tolerances,
                )
                if rec["comparisons"]["cpu_vs_split_step_3d_gpu"]["status"] != "OK":
                    comparison_failures += 1

            try:
                del wf_cpu, wf_sop, wf_3d
            except Exception:
                pass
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

            solvers_ok = all(v.get("status") == "OK" for v in rec["solvers"].values())
            comps_ok = all(v.get("status") == "OK" for v in rec["comparisons"].values()) and len(rec["comparisons"]) == 2
            rec["status"] = "OK" if (solvers_ok and comps_ok) else "ERROR"
            if rec["status"] != "OK":
                rec["na_reason"] = "solver_or_comparison_failure"
        except Exception as exc:
            rec["na_reason"] = f"{type(exc).__name__}: {exc}"
            rec["traceback"] = traceback.format_exc()
        finally:
            rec["ended_ts_utc"] = utc_now()
            reps.append(rec)
            write_json(out_dir / f"{run_id}-rep-{rep:02d}.json", rec)

    post_series = [r["memory"].get("post_cleanup", {}).get("used_mib") for r in reps]
    valid = [x for x in post_series if isinstance(x, (int, float))]
    baseline_used = valid[0] if valid else None
    deltas = [round(x - baseline_used, 3) for x in valid] if baseline_used is not None else []
    peak = max((r["memory"].get("peak", {}).get("used_mib") for r in reps
                if isinstance(r["memory"].get("peak", {}).get("used_mib"), (int, float))), default=None)
    unexplained = any(d > GROWTH_FLAG_MIB for d in deltas[1:])
    retained = any(
        isinstance(r["memory"].get("peak", {}).get("used_mib"), (int, float))
        and r["memory"]["peak"]["used_mib"] > baseline_used + GROWTH_FLAG_MIB
        and isinstance(r["memory"].get("post_cleanup", {}).get("used_mib"), (int, float))
        and abs(r["memory"]["post_cleanup"]["used_mib"] - baseline_used) <= RETAIN_BAND_MIB
        for r in reps
    )
    if unexplained:
        classification = "unexplained_growth"
    elif retained:
        classification = "allocator_retention"
    else:
        classification = "stable_within_band"

    all_reps_ok = all(r["status"] == "OK" for r in reps)
    summary = {
        "schema": "wsl-h7-summary-1.0",
        "run_id": run_id,
        "runtime": args.runtime,
        "producer": {"producer_path": str(Path(__file__).resolve()), "producer_sha256": producer_sha,
                    "producer_version": PRODUCER_VERSION},
        "baseline_h6b_artifact": {"path": str(baseline_path), "sha256": sha256_file(baseline_path)},
        "source_identity": {
            "source_root": str(source_root),
            "git_head": git_head,
            "declared_source_commit": baseline["source_identity"].get("declared_source_commit"),
            "file_sha256": source_hashes,
            "mismatches_vs_h6b": mismatch,
        },
        "config_sha256": config_hash,
        "reps_planned": args.reps,
        "reps_completed": len(reps),
        "reps_ok": sum(1 for r in reps if r["status"] == "OK"),
        "reps_error": sum(1 for r in reps if r["status"] != "OK"),
        "solver_failures": solver_failures,
        "comparison_failures": comparison_failures,
        "sync_failures": sync_failures,
        "cleanup_failures": cleanup_failures,
        "memory": {
            "start": startup.get("memory_start"),
            "nvidia_smi_start": startup.get("nvidia_smi_start"),
            "post_cleanup_used_mib_series": post_series,
            "baseline_post_cleanup_used_mib_rep1": baseline_used,
            "cumulative_delta_mib_from_rep1": deltas,
            "max_cumulative_delta_mib": max(deltas) if deltas else 0.0,
            "deltas_stabilized": bool(len(deltas) >= 2 and deltas[-1] == deltas[-2]),
            "max_pre_cleanup_used_mib": peak,
            "classification": classification,
            "classification_thresholds": {"growth_flag_mib": GROWTH_FLAG_MIB, "retain_band_mib": RETAIN_BAND_MIB},
            "post_cleanup_within_1mib_of_first": bool(
                valid and all(abs(x - valid[0]) <= RETAIN_BAND_MIB for x in valid)
            ),
            "vram_return_to_initial_required": False,
        },
        "nvidia_smi_end": nvidia_smi_snapshot(),
        "reproduction_checks": {
            "all_reps_ok": all_reps_ok,
            "all_comparisons_ok": comparison_failures == 0,
            "memory_no_unexplained_growth": bool(deltas)
            and max(deltas) <= GROWTH_FLAG_MIB
            and (len(deltas) < 2 or deltas[-1] == deltas[-2]),
            "no_unexplained_growth": classification != "unexplained_growth",
            "source_commit_matches_frozen": bool(
                git_head and baseline["source_identity"].get("declared_source_commit")
                and git_head == baseline["source_identity"]["declared_source_commit"]
            ),
            "source_hashes_match_h6b": not mismatch,
        },
        "scope_note": (
            "Independent reproduction from a fresh checkout using a new probe. Reads H6b only for the frozen "
            "configuration, tolerances, and source hashes; does not execute or modify H6b/H6c artifacts. "
            "CuPy 14.2.0 exposes no pool/allocator introspection APIs; accounting uses memGetInfo."
        ),
        "ended_ts_utc": utc_now(),
    }
    summary["reproduction_ok"] = all(summary["reproduction_checks"].values())
    write_json(out_dir / f"{run_id}-summary.json", summary)
    print(json.dumps({
        "runtime": summary["runtime"],
        "reps_planned": summary["reps_planned"],
        "reps_ok": summary["reps_ok"],
        "reps_error": summary["reps_error"],
        "comparison_failures": summary["comparison_failures"],
        "classification": classification,
        "memory_ok": summary["reproduction_checks"]["memory_no_unexplained_growth"],
        "reproduction_ok": summary["reproduction_ok"],
    }, indent=2))
    return 0 if summary["reproduction_ok"] else 2


if __name__ == "__main__":
    sys.exit(main())