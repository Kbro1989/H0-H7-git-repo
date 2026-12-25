# Lifecycle Semantics for H0–H7 Evidence

## Purpose
Explain the meaning of `status: ERROR` appearing in startup records while the corresponding summary records a successful run. This is not a contradiction — it reflects distinct stages of the execution pipeline.

## Fields

### `startup_status` (appears in startup JSONs)
- **Meaning:** Result of the initialization / preflight phase.
- **Possible values:**
  - `OK` — all prerequisites met (imports, CUDA device enumeration, grid setup).
  - `ERROR` — a prerequisite failed (missing module, CUDA device not available, grid dimensions out of range).
  - `NOT_RUN` — the startup phase was skipped.
- **What it does NOT indicate:** Whether the solver actually executed successfully. It only reports the state before any solver runs.

### `execution_status` (not always present; added in later artifact versions)
- **Meaning:** Result of the actual solver execution repeated across N replications.
- **Possible values:**
  - `OK` — all solver paths (CPU, GPU, split-step 3D GPU) completed without unhandled exception.
  - `ERROR` — at least one solver path raised an unhandled exception.
  - `NOT_RUN` — execution was skipped (e.g., early termination, resource exhaustion).

### `acceptance_status` (present in the cross‑runtime summary)
- **Meaning:** Final gate outcome after all replications, comparisons, and memory‑stability checks.
- **Possible values:**
  - `PASS` — all checks (repetitions, solver successes, comparisons, memory stability, source‑identity matches) succeeded.
  - `FAIL` — one or more checks failed.
  - `NOT_RUN` — the gate was not executed (e.g., skipped during a prior phase).

## Why the discrepancy exists

The H6C/H7 **startup** record captures the state **before** any solver runs — imports are verified, the CUDA device is enumerated, the grid and potential are constructed. If any of those checks fail, the startup record bears `status: ERROR`, but the run may still be skipped or aborted before any solver code runs.

The **summary** record captures the outcome **after** N replications, comparisons, memory‑stability checks, and source‑identity verification. A run can have `status: ERROR` in startup and still produce a `PASS` summary if the replications themselves completed without solver exceptions, comparisons passed, and memory stabilized.

## How to read the artifacts

1. **Read the startup JSON first** to check imports, CUDA device, and grid setup.
2. **Read the summary JSON** to check the final gate outcome (repetitions OK, comparisons OK, memory stable, source identity matches).
3. **If startup has `status: ERROR` but summary has `reproduction_ok: true`**, the discrepancy is expected — the startup was a preflight check, not a test of solver correctness.

## Documentation Artifacts

- `docs/lifecycle_semantics.md` in this repository explains the semantics in detail.
- `H6C-stage1-py311-*.json` / `H7-stage1-py311-*.json` / `H7-stage2-py314-*.json` contain the startup records.
- `H6C-stage1-py311-*-summary.json` / `H6C-stage2-py314-*-summary.json` / `H7-stage1-py311-*-summary.json` / `H7-stage2-py314-*-summary.json` contain the final acceptance records.

---
*Do not relabel historical records. Preserve their original hashes and explain the semantics in documentation.*
