#!/usr/bin/env python3
"""H7 verifier: fresh-source identity, independent reproduction results, H0-H6 non-modification."""
import hashlib
import json
import sys
from pathlib import Path

H7 = Path("/home/krist/projects/hardware-smoke/evidence-h7")
H6B = Path("/home/krist/projects/hardware-smoke/evidence")
H6C = Path("/home/krist/projects/hardware-smoke/evidence-h6c")
GROWTH_FLAG_MIB = 16.0


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def mem_ok(runtime_entry: dict) -> bool:
    d = runtime_entry.get("deltas") or [0.0]
    return (
        runtime_entry["classification"] != "unexplained_growth"
        and max(d) <= GROWTH_FLAG_MIB
        and (len(d) < 2 or d[-1] == d[-2])
    )


def main():
    pre = load(H7 / "H7-pre-h0h6-before.json")
    current = []
    for pat in ("H6B-stage1-py311-*.json", "H6B-stage2-py314-*.json"):
        current.extend(sorted(H6B.glob(pat)))
    current.extend(sorted(H6C.rglob("*")))
    current = [p for p in current if p.is_file()]
    current_map = {str(p): sha256_file(p) for p in sorted(current)}
    pre_map = {e["path"]: e["sha256"] for e in pre["artifacts"]}
    missing = sorted(set(pre_map) - set(current_map))
    added = sorted(set(current_map) - set(pre_map))
    changed = sorted(p for p in set(pre_map) & set(current_map) if pre_map[p] != current_map[p])
    h0h6_unchanged = not missing and not added and not changed

    summaries = sorted(
        p for p in H7.glob("H7-*-summary.json")
        if p.name != "H7-cross-runtime-summary.json"
    )
    if len(summaries) != 2:
        print("EXPECTED_2_H7_RUNTIME_SUMMARIES", len(summaries))
        return 2

    h6b_cache = {}
    runtimes = []
    all_ok = True
    for sm_path in summaries:
        sm = load(sm_path)
        rt = sm["runtime"]
        baseline_path = Path(sm["baseline_h6b_artifact"]["path"])
        if baseline_path not in h6b_cache:
            h6b_cache[baseline_path] = load(baseline_path)
        h6b = h6b_cache[baseline_path]
        checks = sm["reproduction_checks"]
        hashes_match = sm["source_identity"]["file_sha256"] == h6b["source_identity"]["file_sha256"]
        commit_ok = bool(checks.get("source_commit_matches_frozen"))
        deltas = sm["memory"]["cumulative_delta_mib_from_rep1"]
        entry = {
            "runtime": rt,
            "summary_path": str(sm_path),
            "summary_sha256": sha256_file(sm_path),
            "reps_planned": sm["reps_planned"],
            "reps_ok": sm["reps_ok"],
            "reps_error": sm["reps_error"],
            "solver_failures": sm["solver_failures"],
            "comparison_failures": sm["comparison_failures"],
            "sync_failures": sm["sync_failures"],
            "cleanup_failures": sm["cleanup_failures"],
            "classification": sm["memory"]["classification"],
            "post_cleanup_series": sm["memory"]["post_cleanup_used_mib_series"],
            "deltas": deltas,
            "max_cumulative_delta_mib": sm["memory"].get("max_cumulative_delta_mib"),
            "deltas_stabilized": sm["memory"].get("deltas_stabilized"),
            "config_sha256": sm["config_sha256"],
            "git_head": sm["source_identity"].get("git_head"),
            "source_commit_matches": commit_ok,
            "hashes_match_h6b": hashes_match,
            "reproduction_checks": checks,
            "memory_ok": mem_ok({
                "classification": sm["memory"]["classification"],
                "deltas": deltas,
            }),
            "reproduction_ok": sm.get("reproduction_ok"),
        }
        runtime_ok = (
            sm["reps_planned"] == 3
            and sm["reps_completed"] == 3
            and sm["reps_ok"] == 3
            and sm["reps_error"] == 0
            and sm["solver_failures"] == 0
            and sm["comparison_failures"] == 0
            and sm["sync_failures"] == 0
            and sm["cleanup_failures"] == 0
            and sm.get("reproduction_ok") is True
            and bool(checks.get("all_reps_ok"))
            and bool(checks.get("all_comparisons_ok"))
            and bool(checks.get("memory_no_unexplained_growth"))
            and bool(checks.get("no_unexplained_growth"))
            and bool(checks.get("source_commit_matches_frozen"))
            and bool(checks.get("source_hashes_match_h6b"))
            and hashes_match
            and commit_ok
            and entry["memory_ok"]
        )
        all_ok &= runtime_ok
        entry["runtime_ok"] = runtime_ok
        runtimes.append(entry)

    config_hashes = {r["config_sha256"] for r in runtimes}
    cross_ok = (
        len(runtimes) == 2
        and all(r["runtime_ok"] for r in runtimes)
        and len(config_hashes) == 1
        and h0h6_unchanged
    )
    all_ok &= cross_ok
    out = {
        "schema": "wsl-h7-cross-runtime-summary-1.0",
        "h7_fresh_source": "/home/krist/h7-src",
        "frozen_commit": "bf2d342bb0bd651cbb630cecec7b2e856ece7216",
        "runtimes": runtimes,
        "config_sha256_set": sorted(config_hashes),
        "single_config_across_runtimes": len(config_hashes) == 1,
        "h0h6_unchanged": {
            "before_snapshot": str(H7 / "H7-pre-h0h6-before.json"),
            "artifact_count_before": pre["artifact_count"],
            "missing": missing,
            "added": added,
            "changed": changed,
            "unchanged": h0h6_unchanged,
        },
        "checks": {
            "two_h7_runtimes_present": len(runtimes) == 2,
            "three_independent_reps_each": all(r["reps_ok"] == 3 for r in runtimes),
            "all_solver_and_comparisons_pass": all(
                r["solver_failures"] == 0 and r["comparison_failures"] == 0 for r in runtimes
            ),
            "memory_no_unexplained_growth": all(r["memory_ok"] for r in runtimes),
            "source_identity_matches_frozen_bf2d342": all(
                r["source_commit_matches"] and r["hashes_match_h6b"] for r in runtimes
            ),
            "single_config_across_runtimes": len(config_hashes) == 1,
            "h0h6_artifacts_unchanged": h0h6_unchanged,
        },
        "verdict": "PASS" if all_ok else "FAIL",
    }
    out_path = H7 / "H7-cross-runtime-summary.json"
    out_path.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=2))
    return 0 if all_ok else 2


if __name__ == "__main__":
    sys.exit(main())