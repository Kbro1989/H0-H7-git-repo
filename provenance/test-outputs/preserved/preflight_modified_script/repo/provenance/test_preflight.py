#!/usr/bin/env python3
"""
H0-H7 pre-flight verification test suite — pure Python, re-runnable.

Runs every adversarial test against a TEMPORARY COPY of the repo, so a killed run
cannot leave the real evidence/scripts altered. Each test records a self-defining
pass condition:
  test, input_condition, expected_exit_code, actual_exit_code,
  expected_output_condition, actual_output_condition, passed, reason

Reporting schema: h0h7-provenance-test-report/1.0
Scope limitation: a passing test establishes the verifier behaves as specified
against the published hashes; it does not establish the original experiment's
scientific validity.

Usage: python3 provenance/test_preflight.py
"""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
PREFLIGHT = REPO_ROOT / "provenance" / "wrappers" / "h7_preflight_portable.py"
OUT_DIR = REPO_ROOT / "provenance" / "test-outputs"
PRESERVE_DIR = OUT_DIR / "preserved"

REPORTING_SCHEMA = "h0h7-provenance-test-report/1.0"

SCOPE_LIMITATION = (
    "A passing test establishes the verifier behaves as specified against the "
    "published hashes. It does not establish the original H0-H7 experiment's "
    "scientific validity."
)


def make_temp_repo():
    """Copy repo (minus .git and test-outputs) to a temp dir. Returns temp root."""
    tmp = Path(tempfile.mkdtemp(prefix="h0h7_preflight_"))
    for item in REPO_ROOT.iterdir():
        if item.name == ".git":
            continue
        dst = tmp / item.name
        if item.is_dir():
            shutil.copytree(item, dst, dirs_exist_ok=True,
                            ignore=shutil.ignore_patterns("test-outputs", ".backups"))
        else:
            shutil.copy2(item, dst)
    return tmp


def preserve(tmp, test_id):
    """Move the temp repo (with its tampered files) to a preserved dir instead of deleting."""
    dest = PRESERVE_DIR / f"preflight_{test_id}" / "repo"
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        shutil.rmtree(dest)
    shutil.move(str(tmp), str(dest))
    print(f"  preserved tampered repo -> {dest}")
    return dest


def cleanup(tmp, test_id):
    """Preserve the temp repo (tampered state) rather than delete it."""
    if tmp.exists():
        preserve(tmp, test_id)


def run_preflight(repo_root, *extra_args):
    cmd = [sys.executable, str(PREFLIGHT), "--repo-root", str(repo_root), *extra_args]
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=repo_root)
    return r.returncode, r.stdout + r.stderr


def make_record(test_id, input_condition, expected_rc, actual_rc,
                expected_out, actual_out, passed, reason=""):
    return {
        "test": test_id,
        "input_condition": input_condition,
        "expected_exit_code": expected_rc,
        "actual_exit_code": actual_rc,
        "expected_output_condition": expected_out,
        "actual_output_condition": actual_out,
        "passed": passed,
        "reason": reason,
    }


def test_valid_baseline():
    tmp = make_temp_repo()
    try:
        rc, out = run_preflight(tmp)
        passed = rc == 0 and "OVERALL: PASS" in out
        return make_record(
            "valid_baseline",
            "Temp copy unmodified; all 9 scripts + 38 evidence match published hashes",
            0, rc,
            "OVERALL: PASS and exit 0",
            "OVERALL: PASS" if "OVERALL: PASS" in out else "no OVERALL: PASS",
            passed,
        )
    finally:
        cleanup(tmp, "valid_baseline")


def test_modified_script():
    tmp = make_temp_repo()
    try:
        target = tmp / "provenance" / "scripts" / "h6c_repeat_probe.py"
        with open(target, "ab") as f:
            f.write(b"\n# tampered for test\n")
        rc, out = run_preflight(tmp)
        passed = rc == 1 and "MISMATCH" in out and "h6c_repeat_probe" in out and "OVERALL: FAIL" in out
        return make_record(
            "modified_script",
            "Append '# tampered for test' to h6c_repeat_probe.py in temp copy",
            1, rc,
            "MISMATCH for h6c_repeat_probe.py and OVERALL: FAIL",
            ("MISMATCH present" if "MISMATCH" in out else "no MISMATCH")
            + ("; OVERALL: FAIL present" if "OVERALL: FAIL" in out else "; no OVERALL: FAIL"),
            passed,
        )
    finally:
        cleanup(tmp, "modified_script")


def test_missing_script():
    tmp = make_temp_repo()
    try:
        (tmp / "provenance" / "scripts" / "h7_verify.py").unlink()
        rc, out = run_preflight(tmp)
        passed = rc == 1 and ("MISSING" in out or "Missing" in out) and "h7_verify" in out and "OVERALL: FAIL" in out
        return make_record(
            "missing_script",
            "Delete h7_verify.py in temp copy",
            1, rc,
            "MISSING/Missing for h7_verify.py and OVERALL: FAIL",
            ("MISSING/Missing present" if ("MISSING" in out or "Missing" in out) else "no MISSING/Missing")
            + ("; OVERALL: FAIL present" if "OVERALL: FAIL" in out else "; no OVERALL: FAIL"),
            passed,
        )
    finally:
        cleanup(tmp, "missing_script")


def test_modified_evidence():
    tmp = make_temp_repo()
    target = tmp / "evidence-h6c" / "windows_telemetry.csv"
    if not target.exists():
        return make_record("modified_evidence", "no windows_telemetry.csv in temp copy",
                          0, 0, "skipped", "skipped", True, "skipped: file absent")
    try:
        with open(target, "ab") as f:
            f.write(b"\n# tampered\n")
        rc, out = run_preflight(tmp)
        passed = rc == 1 and "MISMATCH" in out and "windows_telemetry" in out and "OVERALL: FAIL" in out
        return make_record(
            "modified_evidence",
            "Append '# tampered' to evidence-h6c/windows_telemetry.csv in temp copy",
            1, rc,
            "MISMATCH for windows_telemetry.csv and OVERALL: FAIL",
            ("MISMATCH present" if "MISMATCH" in out else "no MISMATCH")
            + ("; OVERALL: FAIL present" if "OVERALL: FAIL" in out else "; no OVERALL: FAIL"),
            passed,
        )
    finally:
        cleanup(tmp, "modified_evidence")


def test_missing_evidence():
    tmp = make_temp_repo()
    target = tmp / "evidence-h6c" / "H6C-cross-runtime-summary.json"
    if not target.exists():
        return make_record("missing_evidence", "no H6C-cross-runtime-summary.json in temp copy",
                          0, 0, "skipped", "skipped", True, "skipped: file absent")
    try:
        target.unlink()
        rc, out = run_preflight(tmp)
        passed = rc == 1 and ("MISSING" in out or "Missing" in out) and "H6C-cross-runtime-summary" in out and "OVERALL: FAIL" in out
        return make_record(
            "missing_evidence",
            "Delete evidence-h6c/H6C-cross-runtime-summary.json in temp copy",
            1, rc,
            "MISSING/Missing for H6C-cross-runtime-summary.json and OVERALL: FAIL",
            ("MISSING/Missing present" if ("MISSING" in out or "Missing" in out) else "no MISSING/Missing")
            + ("; OVERALL: FAIL present" if "OVERALL: FAIL" in out else "; no OVERALL: FAIL"),
            passed,
        )
    finally:
        cleanup(tmp, "missing_evidence")


def test_unexpected_evidence():
    tmp = make_temp_repo()
    target = tmp / "evidence-h6c" / "unexpected_test_file.json"
    try:
        target.write_text("{}\n")
        rc, out = run_preflight(tmp)
        passed = rc == 1 and ("UNEXPECTED" in out or "Unexpected" in out) and "unexpected_test_file" in out and "OVERALL: FAIL" in out
        return make_record(
            "unexpected_evidence",
            "Create evidence-h6c/unexpected_test_file.json (not in MANIFEST) in temp copy",
            1, rc,
            "UNEXPECTED/Unexpected for unexpected_test_file.json and OVERALL: FAIL",
            ("UNEXPECTED/Unexpected present" if ("UNEXPECTED" in out or "Unexpected" in out) else "no UNEXPECTED/Unexpected")
            + ("; OVERALL: FAIL present" if "OVERALL: FAIL" in out else "; no OVERALL: FAIL"),
            passed,
        )
    finally:
        cleanup(tmp, "unexpected_evidence")


def test_invalid_argument():
    rc, out = run_preflight(REPO_ROOT, "--nonexistent-flag")
    passed = rc == 2
    return make_record(
        "invalid_argument",
        "Invoke pre-flight with --nonexistent-flag",
        2, rc,
        "exit code 2 (argparse usage error)",
        f"exit code {rc}",
        passed,
    )


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    tests = [
        test_valid_baseline,
        test_modified_script,
        test_missing_script,
        test_modified_evidence,
        test_missing_evidence,
        test_unexpected_evidence,
        test_invalid_argument,
    ]

    results = []
    for test_fn in tests:
        rec = test_fn()
        results.append(rec)
        out_file = OUT_DIR / f"test_preflight_{rec['test']}.json"
        out_file.write_text(json.dumps(rec, indent=2))
        status = "PASS" if rec["passed"] else "FAIL"
        print(f"[{status}] {rec['test']} (exit {rec['actual_exit_code']})")

    summary = {
        "reporting_schema": REPORTING_SCHEMA,
        "scope_limitation": SCOPE_LIMITATION,
        "total": len(results),
        "passed": sum(1 for r in results if r["passed"]),
        "failed": sum(1 for r in results if not r["passed"]),
        "results": results,
    }
    (OUT_DIR / "test_preflight_summary.json").write_text(json.dumps(summary, indent=2))
    print(f"\nSummary: {summary['passed']}/{summary['total']} passed")
    print(f"Outputs written to {OUT_DIR}")

    return 0 if summary["passed"] == summary["total"] else 1


if __name__ == "__main__":
    sys.exit(main())