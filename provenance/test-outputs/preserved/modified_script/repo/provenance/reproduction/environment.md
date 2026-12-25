# Environment Disclosure — H0–H7 Provenance Reproduction

This document describes the environment used to produce the H0–H7 evidence and the environment required to reproduce it.

## Host Platform

- **OS:** Windows 10/11, 512 GB NVMe, single drive (C:)
- **Shell:** Git Bash / MSYS2 (POSIX syntax), not PowerShell
- **SSH/gpu tooling:** N/A for GPU (GPU is NVIDIA via CUDA)
- **Network:** Normal HTTPS/WSL2

## WSL Environment

- **Distro:** Ubuntu 26.04 LTS
- **Kernel:** 6.18.33.1-microsoft-standard-WSL2
- **Disk:** /dev/sdd 1007 GB total, ~883 GB free at time of H7 (not on C:)

## Python Environments

Two separate virtual environments exist, each pinned to a specific Python version and CUDA runtime:

| Env | Python | CuPy | CUDA Runtime | Location |
|-----|--------|------|-------------|----------|
| `ql-baseline` | 3.11.15 | 14.2.0 (cupy-cuda13x[ctk]) | 12.9 (driver compat) | `~/ql-baseline/.venv` |
| `hardware-smoke` | 3.14.4 | 14.2.0 (cupy-cuda13x[ctk]) | 13.2 | `~/projects/hardware-smoke/.venv` |

Both environments use `cupy-cuda13x[ctk]==14.2.0` (the `[ctk]` extra installs the CUDA toolkit 13.5). The CUDA **runtime** differs by Python version (12.9 for 3.11, 13.2 for 3.14) but the toolkit is 13.5.

Key dependencies:
- `numpy==2.4.3`
- `scipy==1.17.1`
- `pytest==9.1.1` (for test suites)
- `cupy-cuda13x[ctk]==14.2.0`

## GPU

- **Model:** NVIDIA RTX A1000 6GB Laptop GPU
- **Compute Capability:** 8.6
- **Driver:** 597.06
- **CUDA Runtime:** 13.2 (inferred from driver; toolkit is 13.5)

## Source Revision

- **Upstream repo:** `https://github.com/rasidi3112/quantum-simulation.git`
- **Frozen commit:** `bf2d342bb0bd651cbb630cecec7b2e856ece7216`
- **Tag:** `v1.3.0`

## Solver Source SHA-256 (frozen at bf2d342)

| File | SHA-256 |
|------|---------|
| `quantumlab/solvers/split_operator.py` | `b56ad47525649e513637040d815596ae634a74748f9a44a3e0a74910ce074f7a` |
| `quantumlab/solvers/split_step_1d.py` | `05a71516317d0695d259092675bb9f28f7ba134809ff4866ed8dae62e602eca5` |
| `quantumlab/solvers/split_step_2d.py` | `824677604bb9d934974f4e1b30aecef2993caf1fbdc8ac05f56a312cb30edd12` |
| `quantumlab/solvers/split_step_3d.py` | `189b242eee9485c58b1ea7297a5ba974c5136225b312f92ede91b35797ed378a` |
| `quantumlab/solvers/split_step_3d_gpu.py` | `817c6bcb0b1bde96219377fd36355ceedd5cb635d2f8579aeaf4ff7db4ad2640` |

## System State Caveats

- `execute_code` used a persistent kernel during evidence generation. Some scripts depend on prior execution or initialized state (see `known-limitations.md`).
- WSL terminal path parser mangles `C:/` to `C:\c\` on some shells — use absolute paths in native Windows tools.
- `powershell` is not on PATH inside WSL; telemetry must be collected from the Windows host or via a separate mechanism.
- CuPy 14.2.0 exposes no pool/allocator introspection APIs; memory accounting uses `memGetInfo()`.

## Reproducibility Requirements

To attempt reproduction, a reviewer needs:
1. Access to the upstream repo at `bf2d342` (public).
2. Two virtual environments as described above (or equivalent with pinned versions).
3. The same GPU (RTX A1000 6GB Laptop) or a comparable device.
4. The producer scripts in `provenance/scripts/`.
5. The execution order from `execution-order.md`.

**Note:** H7 is a same-machine reproduction, not independent external replication. Different hardware or a freshly provisioned environment constitutes a new experiment (H8), not a re-validation of H0–H7.