# Provenance Package for H0-H7 Hardware Acceptance Evidence

This directory contains the producer scripts and environment documentation
that generated the H0–H7 acceptance evidence artifacts.

## Reproduction Contract

The `reproduction/` directory contains the complete reproduction package:

| File | Purpose |
|------|---------|
| `environment.md` | Host, WSL, Python, CuPy, CUDA, GPU, and source revision details |
| `execution-order.md` | Exact order of execution: pre-flight → H6b → H6c → H7 → telemetry, with working directories, runtime selection, arguments, and expected outputs |
| `known-limitations.md` | Persistent-kernel state, host-specific shell problems, unavailable dependencies, memory accounting caveats, telemetry CSV mode change, manifest filename casing, and evidence freeze status |

All three reproduction files are additive and do not modify the frozen H0–H7 acceptance baseline or any of the 38 evidence artifacts.

## Scripts (9 files)
| Script | Purpose |
|--------|---------|
| h6c_repeat_probe.py | 10-iteration repetition runner for H6c |
| probe_cupy_pool.py | CuPy pool introspection (no APIs available) |
| summarize_h6b.py | Source hash verification for H6b |
| verify_h6b_sources.py | H6b source hash validation |
| h7_reproduce_probe.py | 3-repetition per-runtime runner for H7 |
| h7_verify.py | Cross-runtime verifier for H7 |
| h7_preflight.py | Pre-run hash snapshot for H7 |
| run_h6c.sh | Shell orchestrator for H6c (10 reps × 3 solver paths) |
| run_h7.sh | Shell orchestrator for H7 (3 reps × 2 runtimes) |

## Environment Disclosure
- **Host:** Windows 10, 512 GB NVMe, no D: drive
- **WSL:** Ubuntu 26.04 LTS, kernel 6.18.33.1-microsoft-standard-WSL2
- **Python:** 3.11.15 (venv at `~/ql-baseline/.venv`) and 3.14.4 (venv at `~/projects/hardware-smoke/.venv`)
- **CuPy:** 14.2.0 in both environments
- **CUDA runtime:** 13.2 (driver compat 13.2)
- **NVIDIA GPU:** RTX A1000 6GB Laptop GPU, CC 8.6
- **Relevant dependencies:** numpy 2.4.3, scipy 1.17.1, pytest 9.1.1

## Execution Contract
- H6C: 10 iterations × 2 runtimes = 20 solver executions per runtime, 60 total
- H7: 3 repetitions × 2 runtimes = 6 total executions
- All runs used fresh source checkout at `bf2d342` (tag `v1.3.0`)
- No dependency installs, source modifications, commits, pushes, or deletions
- No modifications to the CPD audit repo or its evidence records
- Cuype 14.2.0 exposes no pool/allocator introspection APIs; accounting uses `memGetInfo()`

## Known Limitations
- Persistent-kernel state in `execute_code` can affect reproducibility
- WSL terminal path parser mangles `C:/` to `C:\c\` — use absolute paths
- WSL NVML limitations: physical GPU sensors remain authoritative on Windows
- Cuype pool retention (~18 MiB) is expected, not a growth signal
- 10-iteration configuration is the accepted test; 10-total-execution is separate

## Relationship to H0–H7 Acceptance
- The original 38 evidence artifacts (in evidence-h6c/ and evidence-h7/) remain immutable and hash-verified
- This provenance package is additive — it does not modify or invalidate the acceptance baseline
- The acceptance register (H0–H7 COMPLETE, Dec 24, 2026) is preserved unchanged
- Independent reproduction using these scripts on a different host would constitute a new experiment (H8), not a re-validation of H0–H7

---
*This provenance package is separate from and does not modify the CPD audit repo
(`C:\Users\krist\Desktop\quantum-simulation-cpd-audit-2026-11-20`).*