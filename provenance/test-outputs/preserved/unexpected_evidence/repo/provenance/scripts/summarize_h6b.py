#!/usr/bin/env python3
"""Summarize H6b Stage 1 evidence and verify hashes against disk (read-only)."""
import glob
import hashlib
import json
import os
import sys

EVID = "/home/krist/projects/hardware-smoke/evidence"
PROBE = "/mnt/c/Users/krist/.gemini/antigravity-cli/brain/83ae86af-fa22-40b4-8329-447a428d9e96/scratch/h6b_solver_probe.py"


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    files = sorted(glob.glob(os.path.join(EVID, "H6B-*.json")))
    arts = [f for f in files if not f.endswith(".manifest.json")]
    if not arts:
        print("NO_H6B_ARTIFACTS")
        return 1
    ok_all = True
    probe_sha = sha256_file(PROBE)
    print("PROBE_SHA256", probe_sha)
    for art in arts:
        d = json.load(open(art))
        sidecar = art[:-len(".json")] + ".manifest.json"
        m = json.load(open(sidecar))
        art_sha = sha256_file(art)
        print("\n== ARTIFACT", os.path.basename(art))
        print("stage", d.get("stage"))
        print("run_id", d.get("run_id"))
        print("status", d.get("status"), "| na_reason", d.get("na_reason"))
        print("producer_sha256_match_disk", d.get("producer", {}).get("producer_sha256") == probe_sha)
        print("manifest_artifact_sha_match_disk", m.get("artifact_sha256") == art_sha)
        print("manifest_producer_sha_match_artifact", m.get("producer_sha256") == d.get("producer", {}).get("producer_sha256"))
        print("python", d.get("environment", {}).get("python_version"), "| cupy", d.get("environment", {}).get("cupy_version"))
        print("gpu", d.get("environment", {}).get("gpu_identity"), "| cc", d.get("environment", {}).get("compute_capability"))
        print("cuda_runtime", d.get("environment", {}).get("cuda_runtime_version"),
              "| driver_cuda_compat", d.get("environment", {}).get("driver_cuda_compatibility"))
        print("source_commit", d.get("source_identity", {}).get("declared_source_commit"))
        print("memory_before_cupy", d.get("memory_before", {}).get("cupy"))
        print("memory_after_cupy", d.get("memory_after", {}).get("cupy"))
        print("duration_ms", d.get("duration_ms"))
        print("solvers:")
        for k, v in d.get("solvers", {}).items():
            print("  ", k, "|", v.get("status"), "| backend", v.get("backend_used"),
                  "| norm_err", v.get("norm_abs_error_from_1"), "| e_drift", v.get("energy_rel_drift"),
                  "| ms", v.get("duration_ms"))
        print("comparisons:")
        for k, v in d.get("comparisons", {}).items():
            print("  ", k, "|", v.get("status"), "| psi_max_diff", v.get("psi_max_abs_diff"),
                  "| energy_abs_diff", v.get("energy_abs_diff"),
                  "| pos_max", v.get("position_max_abs_diff"), "| norm_diff", v.get("norm_abs_diff"))
        print("scope_note", d.get("scope_note"))
        good = (
            d.get("status") == "OK"
            and m.get("artifact_sha256") == art_sha
            and d.get("producer", {}).get("producer_sha256") == probe_sha
            and all(s.get("status") == "OK" for s in d.get("solvers", {}).values())
            and all(c.get("status") == "OK" for c in d.get("comparisons", {}).values())
        )
        print("VERDICT", "PASS" if good else "FAIL")
        ok_all = ok_all and good
    print("\nOVERALL", "PASS" if ok_all else "FAIL")
    return 0 if ok_all else 2


if __name__ == "__main__":
    sys.exit(main())