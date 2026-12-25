# H0–H7 Provenance Package — Reporting Contract and Scope

This document defines how the H0–H7 provenance package reports acceptance, and
the limits of what a passing report actually claims.

## 1. Reporting schema

Both the verifier and the pre-flight wrapper emit JSON under the schema
`h0h7-provenance-report/1.0`. Each report carries:

- `reporting_schema` — version identifier.
- `criteria` — C1–C4 with `definition` and (where applicable) `expected_source`.
- `scope_limitation` — the claim boundary (see §4).
- `implementation.verifier_sha256` — hash of the verifier that produced the report.
- `results` — per-category passed/failed/total, plus missing/unexpected/mismatch counts.
- `passed` — overall boolean.
- `detail` — per-file statuses.

Test suites emit `h0h7-provenance-test-report/1.0`, where each test record carries:
`test`, `input_condition`, `expected_exit_code`, `actual_exit_code`,
`expected_output_condition`, `actual_output_condition`, `passed`, `reason`.

## 2. Acceptance criteria (C1–C4)

- **C1 script_integrity** — SHA-256(actual_script) == SHA-256(expected_script),
  expected source `provenance/SHA256SUMS`.
- **C2 evidence_integrity** — SHA-256(actual_evidence) == SHA-256(manifest_entry),
  expected source `MANIFEST.sha256`.
- **C3 completeness_no_missing** — no expected evidence file is missing.
- **C4 completeness_no_unexpected** — no unexpected evidence files are present.

## 3. Provenance boundaries (preserved)

- The original nine producer scripts are NOT modified. Their hashes are frozen
  against the antigravity originals.
- Historical H0–H7 evidence is NOT regenerated or overwritten.
- The frozen acceptance criteria are NOT changed.
- The reporting schema is versioned (`h0h7-provenance-report/1.0`).
- Verifier implementation hashes are recorded in every report.

## 3b. Test-harness preservation (no destructive in-place tampering)

Both test suites (`test_verifier.py`, `test_preflight.py`) copy the repo to a
temporary directory, apply each tamper/missing/unexpected condition to the COPY,
run the verifier against the copy, and then PRESERVE the tampered copy under
`provenance/test-outputs/preserved/<suite>_<test>/repo/` instead of deleting it.
The originals are never modified. A killed run cannot leave real evidence altered,
and the tampered state remains inspectable for audit.

## 3c. Recompute status (H7 verdict recomputation)

`--recompute` attempts to re-run H7 to a temp dir via
`provenance/wrappers/run_h7_portable.py` and compare verdicts, WITHOUT modifying
frozen evidence. It currently reports **BLOCKED**: the H6b baseline artifact(s)
that H7 needs for frozen config/tolerances/hashes are not present in this repo
(the manifest covers only H6C and H7). Supplying an H6b baseline via
`run_h7_portable.py --baseline-artifact` is required to recompute; no stand-in
is substituted. This is an honest blocker, not a silent pass.

## 4. Scope limitation (important)

A verifier passing against published hashes establishes **integrity relative to
those published hashes**. It does **not** independently establish that the
original H0–H7 experiment was scientifically valid.

This distinction is recorded in every report under `scope_limitation` and in the
human-readable output. Passing means: the artifacts match the published digests
and no expected file is missing and no unexpected file is present. It does not
mean the underlying experiment's methodology, reproduction fidelity, or scientific
validity have been independently established.