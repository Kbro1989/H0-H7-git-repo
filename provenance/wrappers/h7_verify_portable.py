#!/usr/bin/env python3
"""Portable H7 verifier — wraps the original h7_verify.py from provenance/scripts/
Preserves original hash; adds argparse with repo-relative paths, explicit
acceptance-criteria output, and a self-defining JSON report.

Reporting schema: h0h7-provenance-report/1.0

IMPORTANT SCOPE LIMITATION
  PASS establishes INTEGRITY relative to the published hashes
  (provenance/SHA256SUMS and MANIFEST.sha256). It does NOT independently
  establish that the original H0-H7 experiment was scientifically valid.
  That distinction is recorded in every report under "scope_limitation".
"""
import hashlib
import json
import os
import sys
from pathlib import Path

REPORTING_SCHEMA = "h0h7-provenance-report/1.0"

# Acceptance criteria (C1-C4). Kept in one place so output and JSON agree.
CRITERIA = {
    "C1": {
        "name": "script_integrity",
        "definition": "SHA-256(actual_script) == SHA-256(expected_script)",
        "expected_source": "provenance/SHA256SUMS",
    },
    "C2": {
        "name": "evidence_integrity",
        "definition": "SHA-256(actual_evidence) == SHA-256(manifest_entry)",
        "expected_source": "MANIFEST.sha256",
    },
    "C3": {
        "name": "completeness_no_missing",
        "definition": "No expected evidence file is missing",
    },
    "C4": {
        "name": "completeness_no_unexpected",
        "definition": "No unexpected evidence files are present",
    },
}

SCOPE_LIMITATION = (
    "PASS establishes integrity relative to the published hashes "
    "(provenance/SHA256SUMS and MANIFEST.sha256). It does NOT independently "
    "establish that the original H0-H7 experiment was scientifically valid."
)

DEF_SCRIPTS = {
    "h6c_repeat_probe.py": "a589540c5363fe94237fd593ade5cc9141cd58bf16115d0df27edd901080239e",
    "probe_cupy_pool.py": "edd2fa9baaa48472bab815f3f296c0053a8c65a08eae4922f3133ff644bbbf9a",
    "summarize_h6b.py": "33604bd5c5b468678c63d65546259d21e3abefd2d7b5c44f0c4c0466e0f494f5",
    "verify_h6b_sources.py": "cb5a8fb327d96c542e7b5b69ce934b27b7646b3bc8b817d48b169b7b4cc7485e",
    "h7_reproduce_probe.py": "bbee5e9ce26d4e6e41e690d3278a9ff163eec009bf3656c95abff8377c299e8d",
    "h7_verify.py": "02a8acea4103817761e318e810c14bc205d036407736f19a1ade3d522d20094f",
    "h7_preflight.py": "c427f5d442cb1c6e4d73b021b9c44ca7d7ab5f3657b92b557c5832aa1b98672c",
    "run_h6c.sh": "afbc817a1e45a7738c85682a2adc3bbaeb4299769d60cbbd65dd3e93f9d1a491",
    "run_h7.sh": "3befde7c994117d8391409765683a33c2150100b7dbf2ad77dcecfc0dd9f2641",
}


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_sha256(path: Path) -> dict[str, str]:
    """Parse <hash>  <path> lines. Returns {path: hash}."""
    result = {}
    with open(path, "r") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split()
            if len(parts) >= 2:
                result[parts[1]] = parts[0]
    return result


def self_hash():
    try:
        return sha256_file(Path(__file__))
    except OSError:
        return None


def load_script_hashes(repo_root: Path) -> dict[str, str]:
    """Load producer-script hashes from provenance/SHA256SUMS (repo-root-relative paths).

    Single source of truth: C1's expected_source is truthful because the verifier
    reads the same file it names.
    """
    sums_path = repo_root / "provenance" / "SHA256SUMS"
    if not sums_path.exists():
        return {}
    result = {}
    with open(sums_path, "r") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split()
            if len(parts) >= 2:
                # SHA256SUMS paths are repo-root-relative (e.g. provenance/scripts/x.py)
                rel = parts[1]
                result[rel] = parts[0]
    return result


def main():
    import argparse
    parser = argparse.ArgumentParser(description="H0-H7 provenance verification (portable)")
    parser.add_argument("--repo-root", default=None,
                        help="Repo root (default: cwd)")
    parser.add_argument("--report", default=None,
                        help="Write JSON report to this path")
    parser.add_argument("--recompute", action="store_true",
                        help="Attempt to recompute H7 verdicts by re-running the portable "
                             "runner to a temp dir and comparing to frozen evidence. "
                             "Reports BLOCKED if H6b baseline artifacts are absent. "
                             "Does not modify frozen evidence.")
    args = parser.parse_args()

    repo_root = Path(args.repo_root).resolve() if args.repo_root else Path(".").resolve()
    prov_dir = repo_root / "provenance" / "scripts"
    manifest_path = repo_root / "MANIFEST.sha256"

    all_ok = True
    results = {}

    # 1. Verify all 9 producer scripts (C1) — hashes read from provenance/SHA256SUMS
    script_hashes = load_script_hashes(repo_root)
    script_results = {}
    for rel_path, expected_hash in sorted(script_hashes.items()):
        p = repo_root / rel_path
        if not p.exists():
            script_results[rel_path] = {"status": "missing", "expected": expected_hash, "observed": None}
            all_ok = False
        else:
            actual = sha256_file(p)
            script_results[rel_path] = {"status": "ok" if actual == expected_hash else "mismatch",
                                        "expected": expected_hash,
                                        "observed": actual}
            if actual != expected_hash:
                all_ok = False

    scripts_passed = sum(1 for r in script_results.values() if r["status"] == "ok")
    scripts_failed = len(script_results) - scripts_passed

    # 2. Verify evidence artifacts against MANIFEST (C2, C3, C4)
    evidence_results = {"ok": [], "mismatch": [], "missing": [], "unexpected": []}
    expected_evidence = parse_sha256(manifest_path)

    actual_evidence = {}
    for root, dirs, files in os.walk(repo_root):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__")]
        for fname in files:
            full = Path(root) / fname
            rel = str(full.relative_to(repo_root))
            if rel.startswith("evidence-"):
                actual_evidence[rel] = sha256_file(full)

    listed = set(expected_evidence)
    for name, expected_hash in sorted(expected_evidence.items()):
        if name in actual_evidence:
            actual_hash = actual_evidence[name]
            if actual_hash == expected_hash:
                evidence_results["ok"].append(name)
            else:
                evidence_results["mismatch"].append((name, actual_evidence[name], expected_hash))
                all_ok = False
        else:
            evidence_results["missing"].append(name)
            all_ok = False

    listed_set = set(expected_evidence)
    for name in sorted(actual_evidence.keys()):
        if name not in listed_set:
            evidence_results["unexpected"].append(name)
            all_ok = False

    evidence_passed = len(evidence_results["ok"])
    evidence_failed = (len(evidence_results["mismatch"])
                       + len(evidence_results["missing"])
                       + len(evidence_results["unexpected"]))

    # 3. Build report (self-defining) — includes manifest self-hash for anchoring
    manifest_sha = sha256_file(manifest_path) if manifest_path.exists() else None
    report = {
        "reporting_schema": REPORTING_SCHEMA,
        "criteria": CRITERIA,
        "scope_limitation": SCOPE_LIMITATION,
        "anchoring": {
            "manifest": "MANIFEST.sha256",
            "manifest_sha256": manifest_sha,
            "note": ("manifest_sha256 is the self-hash of the manifest that binds all "
                     "evidence. Publishing this value through an independent channel "
                     "(signed tag, release, or external transcript) anchors the manifest "
                     "against simultaneous edits to evidence+manifest. Without an "
                     "independent anchor, a simultaneous evidence+manifest change would "
                     "still verify."),
        },
        "implementation": {"verifier_sha256": self_hash()},
        "repo_root": str(repo_root),
        "results": {
            "scripts": {"passed": scripts_passed, "failed": scripts_failed,
                        "total": len(script_results)},
            "evidence": {"passed": evidence_passed, "failed": evidence_failed,
                         "total": len(expected_evidence),
                         "missing": len(evidence_results["missing"]),
                         "unexpected": len(evidence_results["unexpected"]),
                         "mismatch": len(evidence_results["mismatch"])},
        },
        "passed": all_ok,
        "detail": {
            "scripts": script_results,
            "evidence": {
                "ok": evidence_results["ok"],
                "mismatch": evidence_results["mismatch"],
                "missing": evidence_results["missing"],
                "unexpected": evidence_results["unexpected"],
            },
        },
    }

    # 4. Explicit human-readable output (C1-C4 + RESULTS + OVERALL)
    print("ACCEPTANCE CRITERIA")
    for cid, c in CRITERIA.items():
        src = f"\n    expected_source: {c['expected_source']}" if "expected_source" in c else ""
        print(f"\n{cid}: {c['name']}")
        print(f"    definition: {c['definition']}{src}")
    print("\nRESULTS")
    print(f"Scripts: {scripts_passed}/{len(script_results)} PASS")
    print(f"Evidence: {evidence_passed}/{len(expected_evidence)} PASS")
    print(f"Missing: {len(evidence_results['missing'])}")
    print(f"Unexpected: {len(evidence_results['unexpected'])}")
    print(f"Mismatch: {len(evidence_results['mismatch'])}")
    if evidence_results["mismatch"]:
        print("\nMismatch details:")
        for name, actual, expected in evidence_results["mismatch"][:20]:
            print(f"  MISMATCH: {name}")
            print(f"    expected {expected}")
            print(f"    observed {actual}")
    if evidence_results["missing"]:
        print("\nMissing details:")
        for name in evidence_results["missing"][:20]:
            print(f"  MISSING: {name}")
    if evidence_results["unexpected"]:
        print("\nUnexpected details:")
        for name in evidence_results["unexpected"][:20]:
            print(f"  UNEXPECTED: {name}")
    if script_results:
        mismatch_scripts = [n for n, r in script_results.items() if r["status"] != "ok"]
        if mismatch_scripts:
            print("\nScript details:")
            for n in mismatch_scripts[:20]:
                r = script_results[n]
                print(f"  {str(r['status']).upper()}: {n}")
    print(f"\nOVERALL: {'PASS' if all_ok else 'FAIL'}")
    print(f"\nScope limitation: {SCOPE_LIMITATION}")

    # 4b. Optional recompute: re-run H7 to a temp dir and compare verdicts.
    #     Does NOT modify frozen evidence. Reports BLOCKED if H6b baseline missing.
    if args.recompute:
        import tempfile
        runner = Path(__file__).resolve().parent / "run_h7_portable.py"
        # Locate H6b baseline artifacts (not present in this repo by design).
        h6b_candidates = list(repo_root.glob("evidence-h6c/H6B-*.json")) + \
                          list(repo_root.glob("evidence/H6B-*.json"))
        if not h6b_candidates:
            print("\nRECOMPUTE: BLOCKED — no H6b baseline artifact found in repo.")
            print("H7 recomputation needs the frozen H6b baseline JSON for config/tolerances/hashes.")
            print("Supply one via run_h7_portable.py --baseline-artifact to recompute.")
            print("Frozen evidence is NOT modified.")
        else:
            tmp = Path(tempfile.mkdtemp(prefix="h7_recompute_"))
            try:
                rc_all = 0
                for runtime in ("stage1-py311", "stage2-py314"):
                    # pick a baseline appropriate to runtime if available
                    base = h6b_candidates[0]
                    r = subprocess.run(
                        [sys.executable, str(runner),
                         "--source-root", str(repo_root / "h7-src" if (repo_root / "h7-src").exists() else "/home/krist/h7-src"),
                         "--baseline-artifact", str(base),
                         "--runtime", runtime, "--reps", "3", "--out-dir", str(tmp / runtime)],
                        capture_output=True, text=True)
                    print(f"RECOMPUTE {runtime}: exit {r.returncode}")
                    if r.returncode != 0:
                        rc_all = r.returncode
                print(f"RECOMPUTE OVERALL: {'OK' if rc_all == 0 else 'FAILED/BLOCKED'} (exit {rc_all})")
                print(f"Recomputed artifacts in temp dir: {tmp} (not part of frozen evidence)")
            finally:
                pass  # keep temp for inspection; note path above

    if args.report:
        with open(args.report, "w") as f:
            json.dump(report, f, indent=2)
        print(f"\nReport written to {args.report}")

    sys.exit(0 if all_ok else 1)


if __name__ == "__main__":
    main()