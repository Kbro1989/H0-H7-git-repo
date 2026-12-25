# Reproduction Limitations

## H7 Reproduction Scope
H7 establishes reproduction from a **fresh checkout** of the upstream QuantumLab v1.3.0 source (`bf2d342`), using the same physical machine (Windows host + WSL2). It does **not** constitute independent external replication.

### What H7 reproduces
- The same upstream QuantumLab v1.3.0 solver source (`bf2d342`) executes under Python 3.11.15 and 3.14.4.
- CPU vs. GPU numerical agreement for SplitOperatorSolver and SplitStep3DGPU within declared tolerances.
- Post-cleanup memory behavior: one-time 2 MiB increase, then flatlined (classification: `stable_within_band`).
- Config SHA-256 identical across both runtimes: `d637390d4247e5f8136d229bd8c2a14bd757e978ec7295a89ddacb88e0969ebb`.

### What H7 does **not** reproduce
- Independent external replication (different hardware, different OS, freshly provisioned environments).
- Full QuantumLab application acceptance (only selected solver paths are tested).
- Universal Python 3.14 compatibility across QuantumLab (the experiment demonstrates compatibility for the tested solver paths and inputs, not universal compatibility).

### How to cite this work
If referencing H7 in other work, cite the frozen commit and the acceptance register:

```
H7 acceptance record (Dec 24, 2026): fresh checkout at bf2d342 (v1.3.0), 3 reps × 2 Python runtimes, all solver/comparison/sync/cleanup checks PASS, memory classification stable_within_band.
See: https://github.com/Kbro1989/H0-H7-git-repo
```

### Reproduction checklist (for a future H8 or external validation)
1. Clone the frozen source at `bf2d342` (`git clone --depth 1 --branch v1.3.0 https://github.com/rasidi3112/quantum-simulation.git`).
2. Provision a Python 3.11.15 or 3.14.4 virtual environment.
3. Install `cupy-cuda13x[ctk]==14.2.0` (runtime 12.9 for 3.11, runtime 13.2 for 3.14).
4. Import `quantumlab.solvers.split_operator` and `quantumlab.solvers.split_step_3d_gpu`.
5. Run the three solver paths (SplitOperatorCPU, SplitOperatorGPU, SplitStep3DGPU) with the exact parameters from the H6b/H6c acceptance record.
6. Record CPU/GPU numerical agreement, memory before/after, and synchronization outcomes.
7. Compare against the published tolerance thresholds and memory classification.

---

## Correction (Dec 25, 2026): evidence coverage, recompute blocker, telemetry caveat

### Evidence coverage
This repository physically contains **H6C** (26 files) and **H7** (12 files) only.
**H0–H5 and H6a/H6b artifact files are NOT present** in this repo; they are
historical references. An outside reader cannot verify those stages from here.
H7 recomputation is **BLOCKED** on the H6b baseline artifact(s) that H7 needs for
frozen config/tolerances/hashes — those are also absent. No stand-in is
substituted; the portable verifier reports the blocker explicitly
(`h7_verify_portable.py --recompute`).

### Telemetry caveat (windows_telemetry.csv)
The telemetry samples GPU utilization while the RuneScape client
(`rs2client.exe`) was running on the GPU, with substantial client utilization in
the rows. These samples are **not uncontended benchmarks** and must not be read
as GPU performance measurements; they are contextual telemetry from the H6C
window. They should not be treated as performance evidence.

### Licensing
No LICENSE file is present. License selection is the owner's decision and is not
assumed here.

---
*This document describes the limitations of the existing H7 evidence. It does not authorize any modifications to the H0–H7 artifacts or the CPD audit repo.*