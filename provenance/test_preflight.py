#!/usr/bin/env python3
"""
H0-H7 pre-flight verification test suite — pure Python, re-runnable.

Each test records a self-defining pass condition:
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
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
PREFLIGHT = REPO_ROOT / "provenance" / "wrappers" / "h7_preflight_portable.py"
OUT_DIR = REPO_ROOT / "provenance" / "test-outputs"
BACKUP_DIR = REPO_ROOT / "provenance" / "test-outputs" / ".backups"

REPORTING_SCHEMA = "h0h7-provenance-test-report/1.0"

SCOPE_LIMITATION = (
    "A passing test establishes the verifier behaves as specified against the "
    "published hashes. It does not establish the original H0-H7 experiment's "
    "scientific validity."
)

SCRIPTS_DIR = REPO_ROOT / "provenance" / "scripts"


def run_preflight(*extra_args):
    cmd = [sys.executable, str(PREFLIGHT), *extra_args]
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=REPO_ROOT)
    return r.returncode, r.stdout + r.stderr


def backup(path):
    rel = path.relative_to(REPO_ROOT)
    dest = BACKUP_DIR / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, dest)
    return dest


def restore(rel_path, backup_path):
    shutil.copy2(backup_path, REPO_ROOT / rel_path)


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
    rc, out = run_preflight()
    passed = rc == 0 and "OVERALL: PASS" in out
    return make_record(
        "valid_baseline",
        "Repo unmodified; all 9 scripts + 38 evidence match published hashes",
        0, rc,
        "OVERALL: PASS and exit 0",
        "OVERALL: PASS" if "OVERALL: PASS" in out else "no OVERALL: PASS",
        passed,
    )


def test_modified_script():
    target = SCRIPTS_DIR / "h6c_repeat_probe.py"
    bak = backup(target)
    try:
        with open(target, "ab") as f:
            f.write(b"\n# tampered for test\n")
        rc, out = run_preflight()
        passed = rc == 1 and "MISMATCH" in out and "h6c_repeat_probe" in out and "OVERALL: FAIL" in out
        return make_record(
            "modified_script",
            "Append '# tampered for test' to h6c_repeat_probe.py",
            1, rc,
            "MISMATCH for h6c_repeat_probe.py and OVERALL: FAIL",
            ("MISMATCH present" if "MISMATCH" in out else "no MISMATCH")
            + ("; OVERALL: FAIL present" if "OVERALL: FAIL" in out else "; no OVERALL: FAIL"),
            passed,
        )
    finally:
        restore("provenance/scripts/h6c_repeat_probe.py", bak)


def test_missing_script():
    target = SCRIPTS_DIR / "h7_verify.py"
    bak = backup(target)
    try:
        target.unlink()
        rc, out = run_preflight()
        passed = rc == 1 and ("MISSING" in out or "Missing" in out) and "h7_verify" in out and "OVERALL: FAIL" in out
        return make_record(
            "missing_script",
            "Delete h7_verify.py",
            1, rc,
            "MISSING/Missing for h7_verify.py and OVERALL: FAIL",
            ("MISSING/Missing present" if ("MISSING" in out or "Missing" in out) else "no MISSING/Missing")
            + ("; OVERALL: FAIL present" if "OVERALL: FAIL" in out else "; no OVERALL: FAIL"),
            passed,
        )
    finally:
        restore("provenance/scripts/h7_verify.py", bak)


def test_modified_evidence():
    target = REPO_ROOT / "evidence-h6c" / "windows_telemetry.csv"
    if not target.exists():
        return make_record("modified_evidence", "no windows_telemetry.csv present",
                          0, 0, "skipped", "skipped", True, "skipped: file absent")
    bak = backup(target)
    try:
        with open(target, "ab") as f:
            f.write(b"\n# tampered\n")
        rc, out = run_preflight()
        passed = rc == 1 and "MISMATCH" in out and "windows_telemetry" in out and "OVERALL: FAIL" in out
        return make_record(
            "modified_evidence",
            "Append '# tampered' to evidence-h6c/windows_telemetry.csv",
            1, rc,
            "MISMATCH for windows_telemetry.csv and OVERALL: FAIL",
            ("MISMATCH present" if "MISMATCH" in out else "no MISMATCH")
            + ("; OVERALL: FAIL present" if "OVERALL: FAIL" in out else "; no OVERALL: FAIL"),
            passed,
        )
    finally:
        restore("evidence-h6c/windows_telemetry.csv", bak)


def test_missing_evidence():
    target = REPO_ROOT / "evidence-h6c" / "H6C-cross-runtime-summary.json"
    if not target.exists():
        return make_record("missing_evidence", "no H6C-cross-runtime-summary.json present",
                          0, 0, "skipped", "skipped", True, "skipped: file absent")
    bak = backup(target)
    try:
        target.unlink()
        rc, out = run_preflight()
        passed = rc == 1 and ("MISSING" in out or "Missing" in out) and "H6C-cross-runtime-summary" in out and "OVERALL: FAIL" in out
        return make_record(
            "missing_evidence",
            "Delete evidence-h6c/H6C-cross-runtime-summary.json",
            1, rc,
            "MISSING/Missing for H6C-cross-runtime-summary.json and OVERALL: FAIL",
            ("MISSING/Missing present" if ("MISSING" in out or "Missing" in out) else "no MISSING/Missing")
            + ("; OVERALL: FAIL present" if "OVERALL: FAIL" in out else "; no OVERALL: FAIL"),
            passed,
        )
    finally:
        restore("evidence-h6c/H6C-cross-runtime-summary.json", bak)


def test_unexpected_evidence():
    target = REPO_ROOT / "evidence-h6c" / "unexpected_test_file.json"
    bak_dir = BACKUP_DIR / "evidence-h6c"
    bak_dir.mkdir(parents=True, exist_ok=True)
    try:
        target.write_text("{}\n")
        rc, out = run_preflight()
        passed = rc == 1 and ("UNEXPECTED" in out or "Unexpected" in out) and "unexpected_test_file" in out and "OVERALL: FAIL" in out
        return make_record(
            "unexpected_evidence",
            "Create evidence-h6c/unexpected_test_file.json (not in MANIFEST)",
            1, rc,
            "UNEXPECTED/Unexpected for unexpected_test_file.json and OVERALL: FAIL",
            ("UNEXPECTED/Unexpected present" if ("UNEXPECTED" in out or "Unexpected" in out) else "no UNEXPECTED/Unexpected")
            + ("; OVERALL: FAIL present" if "OVERALL: FAIL" in out else "; no OVERALL: FAIL"),
            passed,
        )
    finally:
        if target.exists():
            target.unlink()


def test_invalid_argument():
    rc, out = run_preflight("--nonexistent-flag")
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
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)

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

    if BACKUP_DIR.exists():
        shutil.rmtree(BACKUP_DIR)

    return 0 if summary["passed"] == summary["total"] else 1


if __name__ == "__main__":
    sys.exit(main())