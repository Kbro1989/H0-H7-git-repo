# H0–H7 Hardware Acceptance Evidence

## ⚡ CPU/GPU Reader Baseline (Established Dec 24, 2026)

This repository provides a **baseline for CPU/GPU reader evaluation** — a reproducible, hash-verified record of GPU execution capability under controlled conditions. It is not a full application validation, and its scope is explicitly limited.

### What This Baseline Establishes
- **H0–H5**: Frozen — WSL hardware passthrough, CUDA runtime execution, Python environment stability
- **H6a**: PASS — 1D/2D/3D CuPy FFT execution (float32/float64) across 1D/2D/3D shapes
- **H6b**: PASS — SplitOperatorSolver (CPU+GPU) and SplitStep3DGPU execution on Python 3.11.15 and 3.14.4, with CPU/GPU numerical agreement at ~1e‑14–1e‑15
- **H6c**: PASS — 10 repetitions per runtime, zero solver/cleanup/sync failures, `stable_within_band` memory classification
- **H7**: PASS — Independent reproduction from a fresh checkout (detached at `bf2d342` / tag `v1.3.0`), 3 reps × 2 runtimes, all checks PASS

### What This Baseline Does **NOT** Establish
- Full QuantumLab application validation or solver universal compatibility
- Independent external replication (different hardware/OS)
- Uncontended performance benchmarks (pre-existing GPU allocation and first‑plan JIT affect timings)
- Any solver not explicitly in the tested scope (SplitOperatorSolver and SplitStep3DGPU only)

### Relationship to Your Repos

| Repo | Relationship to this Baseline |
|---|---|
| **CPD Audit Repo** (`C:\Users\krist\Desktop\quantum-simulation-cpd-audit-2026-11-20`) | **Frozen and untouched** — this baseline was produced outside the audit repo. The audit repo's evidence records remain unchanged (Dec 24 2026 freeze). No files were added, removed, or modified in the audit repo during this work. |
| **Quantum Simulation Repo** (`Kbro1989/quantum-simulation`, upstream `rasidi3112/quantum-simulation`) | **Source basis** — the H0–H7 trial used the upstream QuantumLab v1.3.0 source (`bf2d342bb0bd651cbb630cecec7b2e856ece7216`). The solver paths tested (SplitOperatorSolver, SplitStep3DGPU) are from that commit. The CPD audit repo does **not** contain this source. |
| **H0–H7 Git Repo** (`C:\Users\krist\Desktop\H0-H7-git-repo`) | **This repository** — contains the 38 evidence files, hash‑verified manifest, and the CPU/GPU reader baseline documentation. |

### Hardware & Software Environment (at Test Time)
| Component | Python 3.11.15 (Stage 1) | Python 3.14.4 (Stage 2) |
|---|---|---|
| GPU | RTX A1000 6GB Laptop GPU, CC 8.6 | same |
| NVIDIA Driver | 597.06 | 597.06 |
| CuPy | 14.2.0 | 14.2.0 |
| CUDA Runtime | 12.9 (driver compat 13.2) | 13.2 (13020) |
| CUDA Toolkit | 13.5.1 | 13.5.1 |
| NumPy | 2.4.3 | — |
| SciPy | 1.17.1 | — |
| pytest | 9.1.1 | — |

### Evidence Directory Layout
```
evidence-h6c/           # 26 files — H6a–H6c records
  H6C-cross-runtime-summary.json
  H6C-stage1-py311-*.json   (startup + 10 iterations)
  H6C-stage2-py314-*.json   (startup + 10 iterations)
  windows_telemetry.csv     (18 samples, SHA: 17ac41cf…)
evidence-h7/            # 12 files — H7 records
  H7-pre-h0h6-before.json    (30‑artifact hash snapshot)
  H7-stage1-py311-*.json   (startup + 3 reps, Python 3.11.15)
  H7-stage2-py314-*.json   (startup + 3 reps, Python 3.14.4)
  H7-cross-runtime-summary.json
```

### Hash Verification
All 38 artifacts are listed with their SHA‑256 hashes in `MANIFEST.sha256`. To verify:
```bash
sha256sum -c MANIFEST.sha256
```
Every file must match the recorded hash. Any discrepancy indicates the artifact has been altered since the Dec 24, 2026 freeze.

### Reproduction Limitations
- **H7** establishes reproduction on the **same physical machine** (Windows host + WSL2). It is **not** an independent external replication; a different host, different GPU, or freshly provisioned environment would constitute a new experiment.
- **H6b/H6c** used the upstream QuantumLab v1.3.0 source (`bf2d342`) with Python 3.11.15 and 3.14.4 environments. The same source hashes and test configuration were reused across both runtimes.
- No dependency installs, source modifications, commits, pushes, or deletions were performed during the acceptance run.

### Provenance
- **User:** Kbro1989 (GitHub) / Kristain33rs (Cloudflare, kristain33rs@gmail.com)
- **Primary domain:** King Wen quantum collapse state machine (64 hexagrams × 8 phases = 512 states; NOT divination)
- **Works on sovereign AI stack:** King Wen, OpenJarvis, Megatron‑LM‑review, voicebox, Open Design, POG2/POG3, CHROMANUMBER
- **Hardware:** RTX A1000 6GB, Windows 10, 512 GB NVMe, no D: drive, git‑bash shell, PowerShell‑first fs ops

### CPU/GPU Reader Baseline — Summary
This baseline provides a **reproducible, hash‑verified record** that the selected QuantumLab solver paths (SplitOperatorSolver and SplitStep3DGPU) execute on the NVIDIA RTX A1000 6GB under Python 3.11.15/CUDA 12.9 and Python 3.14.4/CUDA 13.2, with CPU/GPU numerical agreement at ~1e‑14–1e‑15. It does **not** establish full QuantumLab application acceptance, nor does it claim uncontended performance. The baseline is scoped to CPU/GPU reader evaluation and is explicitly separated from both the CPD audit repo and the quantum simulation repo — it uses the quantum simulation source (`bf2d342`) as its basis but is a distinct evidence product.

---
*This repository does not modify the CPD audit repo (`C:\Users\krist\Desktop\quantum-simulation-cpd-audit-2026-11-20`) nor its frozen evidence records.*