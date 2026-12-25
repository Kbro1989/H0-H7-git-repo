# Execution Order — H0–H7 Provenance Reproduction

This document specifies the exact order of execution for the H0–H7 producer scripts, including working directories, runtime selection, arguments, and expected outputs.

## Prerequisites

1. Clone the frozen upstream source:
   ```bash
   git clone --depth 1 --branch v1.3.0 https://github.com/rasidi3112/quantum-simulation.git /tmp/ql-baseline
   cd /tmp/ql-baseline
   git checkout bf2d342bb0bd651cbb630cecec7b2e856ece7216
   ```
2. Provision two virtual environments:
   - `~/ql-baseline/.venv` (Python 3.11.15, CuPy 14.2.0, CUDA 12.9)
   - `~/projects/hardware-smoke/.venv` (Python 3.14.4, CuPy 14.2.0, CUDA 13.2)
3. Install dependencies in each:
   ```bash
   pip install cupy-cuda13x[ctk]==14.2.0 numpy==2.4.3 scipy==1.17.1 pytest==9.1.1
   ```
4. Have access to the RTX A1000 6GB GPU (or record unavailability).

## Order of Execution

### Phase 0: Pre-flight (source integrity verification)

1. Verify source hashes match the frozen record:
   ```bash
   python3 provenance/scripts/h7_preflight.py --source-root /tmp/ql-baseline --commit bf2d342bb0bd651cbb630cecec7b2e856ece7216
   ```
   Expected: all 5 solver source hashes match the frozen record.

2. Verify H0–H6 pre/post integrity:
   ```bash
   python3 provenance/scripts/verify_h6b_sources.py --source-root /tmp/ql-baseline
   ```
   Expected: H6b source hashes MATCH; no unexplained divergence.

### Phase 1: H6b (solver source verification)

3. Run H6b source verification:
   ```bash
   python3 provenance/scripts/summarize_h6b.py --source-root /tmp/ql-baseline
   ```
   Expected: 5 source hashes MATCH; NO-EXERCISE marked for 1d/2d.

4. (Optional) Run CuPy pool probe for environment documentation:
   ```bash
   python3 provenance/scripts/probe_cupy_pool.py --venv ~/ql-baseline/.venv
   ```
   Expected: memory accounting via `memGetInfo()`; no pool/introspection APIs available.

### Phase 2: H6c (10-iteration repetition per runtime)

5. Run H6c stage 1 (Python 3.11 / CUDA 12.9):
   ```bash
   bash provenance/scripts/run_h6c.sh --stage1 --venv ~/ql-baseline/.venv --source-root /tmp/ql-baseline
   ```
   Expected: 10/10 OK, `stable_within_band`, ~996.5 MiB post-cleanup.

6. Run H6c stage 2 (Python 3.14 / CUDA 13.2):
   ```bash
   bash provenance/scripts/run_h6c.sh --stage2 --venv ~/projects/hardware-smoke/.venv --source-root /tmp/ql-baseline
   ```
   Expected: 10/10 OK, `stable_within_band`, ~998.5 MiB post-cleanup.

7. Aggregate:
   ```bash
   python3 provenance/scripts/h6c_repeat_probe.py --aggregate
   ```
   Expected: cross-runtime summary PASS, config SHA-256 `d637390d4247e5f8136d229bd8c2a14bd757e978ec7295a89ddacb88e0969ebb`.

### Phase 3: H7 (3 repetitions per runtime)

8. Run H7 stage 1 (Python 3.11 / CUDA 12.9):
   ```bash
   bash provenance/scripts/run_h7.sh --stage1 --venv ~/ql-baseline/.venv --source-root /tmp/ql-baseline
   ```
   Expected: 3/3 OK, memory classification `stable_within_band`.

9. Run H7 stage 2 (Python 3.14 / CUDA 13.2):
   ```bash
   bash provenance/scripts/run_h7.sh --stage2 --venv ~/projects/hardware-smoke/.venv --source-root /tmp/ql-baseline
   ```
   Expected: 3/3 OK, memory classification `stable_within_band`.

10. Verify cross-runtime:
    ```bash
    python3 provenance/scripts/h7_verify.py
    ```
    Expected: H7 cross-runtime summary PASS; prior-artifact integrity 30/30 unchanged; config SHA-256 matches.

### Phase 4: Telemetry (Windows host)

11. Collect Windows telemetry for H6c (host-side, not in WSL):
    ```powershell
    # From Windows PowerShell (NOT WSL)
    # Run h6c_win_telemetry.ps1 against the H6c output directory
    ```
    Expected: 18 data lines, SHA-256 `17ac41cf025bea8aa3a494db4509c898b6a846231b10087946fe6699ff133bd5`.

## Working Directories

- **Source:** `/tmp/ql-baseline` (or equivalent fresh clone of `bf2d342`)
- **Output:** `~/projects/hardware-smoke/evidence-h6c/` and `evidence-h7/` (or equivalent)
- **Scripts:** `provenance/scripts/` (in this repo)
- **WSL:** all commands run from WSL2 shell; `powershell` not on PATH

## Runtime Selection

| Stage | Python | CuPy | CUDA Runtime | Env |
|-------|--------|------|-------------|-----|
| H6c stage1 | 3.11.15 | 14.2.0 | 12.9 | `~/ql-baseline/.venv` |
| H6c stage2 | 3.14.4 | 14.2.0 | 13.2 | `~/projects/hardware-smoke/.venv` |
| H7 stage1 | 3.11.15 | 14.2.0 | 12.9 | `~/ql-baseline/.venv` |
| H7 stage2 | 3.14.4 | 14.2.0 | 13.2 | `~/projects/hardware-smoke/.venv` |

## Expected Outputs

- `H6C-stage1-py311-...-iter-01..10.json` (10 files)
- `H6C-stage2-py314-...-iter-01..10.json` (10 files)
- `H6C-stage1-py311-...-startup.json`, `-summary.json`
- `H6C-stage2-py314-...-startup.json`, `-summary.json`
- `H6C-cross-runtime-summary.json`
- `windows_telemetry.csv` (18 data lines)
- `H7-stage1-py311-...-startup.json`, `-rep-01..03.json`, `-summary.json`
- `H7-stage2-py314-...-startup.json`, `-rep-01..03.json`, `-summary.json`
- `H7-cross-runtime-summary.json`
- `H7-pre-h0h6-before.json`

## Verification Checklist

After running the above, verify:
1. `sha256sum -c MANIFEST.sha256` → all 38 OK (for published artifacts)
2. H6c: 20 iterations per runtime, 60 total solver executions, 0 failures
3. H7: 3 reps per runtime, 6 total, 0 failures
4. Memory classification `stable_within_band` in all summaries
5. Source hashes MATCH frozen record
6. Prior-artifact integrity 30/30 unchanged