# Known Limitations — H0–H7 Provenance Reproduction

This document records the known limitations, caveats, and non-reproducible aspects of the H0–H7 evidence and the producer scripts.

## Persistent-Kernel State (execute_code)

- `execute_code` used a persistent Python kernel during evidence generation.
- Some scripts depend on prior execution or initialized state (e.g., imports loaded, global variables set, file handles open).
- A fresh interpreter may not reproduce identical state without explicit re-initialization.
- **Mitigation:** the execution-order.md specifies the required order and dependencies; any script requiring prior state is documented there.

## Host-Specific Shell Problems

- **WSL terminal path parser:** mangles `C:/` to `C:\c\` on some shells. Use absolute paths in native Windows tools.
- **PowerShell in WSL:** `powershell` is not on PATH inside WSL. Windows telemetry must be collected from the Windows host or via a separate mechanism.
- **Git Bash/MSYS2:** uses POSIX syntax, not PowerShell built-ins. Native Windows tools need `C:/Users/...` forward-slash paths, not MSYS `/c/Users/...`.

## Unavailable Dependencies

- **CuPy 14.2.0:** no pool/allocator introspection APIs (`get_status`, `get_memory_pool_summary`, `allocated_memory`, `reserved_memory` all raise `AttributeError`). Memory accounting uses `memGetInfo()` with NA reasons.
- **WSL NVML limitations:** physical GPU sensors (temperature, power) are authoritative on Windows; WSL NVML may be limited or unavailable. Telemetry must be collected from Windows host.
- **No new venvs/installs on C:** Windows C: had ~1.28 GB free; existing venvs were reused rather than duplicating ~3 GB each.

## Reproducibility Boundaries

- **Same-machine reproduction:** H7 reproduces on the same physical machine (Windows + WSL2). It does **not** constitute independent external replication.
- **H8+ (external replication):** different hardware, freshly provisioned environments, unmodified source. Requires new evidence and a separate acceptance decision.
- **Full QuantumLab application acceptance:** not tested; only selected solver paths (SplitOperatorCPU, SplitOperatorGPU, SplitStep3DGPU).
- **Universal Python 3.14 compatibility:** not claimed; demonstrated only for tested solver paths and inputs.

## Memory Accounting Caveats

- CuPy 14.2.0 pool retention (~18 MiB) is expected, not a growth signal.
- `memGetInfo()` reports free/total memory, not allocator-internal fragmentation. Growth classification uses a 16 MiB threshold and 1 MiB retain band.
- Peak pre-cleanup memory (~1000.5/1002.5 MiB) is from iteration 1; post-cleanup stabilization is at ~996.5/998.5 MiB.

## Telemetry CSV Mode Change

- `evidence-h6c/windows_telemetry.csv` has a **pre-existing, mode-only** working-tree difference relative to HEAD: HEAD/commit state is `100644` (set by commit `34d209f` "Change file permissions for windows_telemetry.csv", which went `100755`→`100644`), while the working tree is `100755` (executable). This is a permission bit only — `git diff --numstat` reports `0 0` (0 insertions, 0 deletions).
- **Content is unchanged and verified**: `sha256sum` = `17ac41cf025bea8aa3a494db4509c898b6a846231b10087946fe6699ff133bd5`, identical to the MANIFEST.sha256 entry and to the HEAD blob (`cfa705e7eaf21d5d4bd628efa3f449fd0eecbb43`). The mode difference is not a content change.
- The working-tree mode (100755) is pre-existing (file mtime 2026-12-24 17:14:28, before this provenance work) and is not introduced by the provenance layer. It is preserved as evidence; no content alteration was made.
- This mode-only diff can appear in `git status`/`git diff` even though file contents are identical.

## Manifest Filename Casing

- Canonical filename: `MANIFEST.sha256` (uppercase) — the single file git tracks and that all verification commands use (`sha256sum -c MANIFEST.sha256`).
- On this Windows/WSL case-insensitive filesystem, the lowercase `manifest.sha256` and uppercase `MANIFEST.sha256` resolve to the **same inode** (verified: identical inode 66428094503801652, same device 69), i.e. one physical file, not two. Git reports it once as `MANIFEST.sha256`.
- The audit report referenced both casings; only one physical file exists. Git records the uppercase name. No duplicate content exists.

## Evidence Freeze

- The 38 original H0–H7 evidence artifacts remain immutable and hash-verified.
- The CPD audit repo (`quantum-simulation-cpd-audit-2026-11-20`) is untouched by this provenance work.
- H0–H5 FROZEN, H6a/H6b/H6c PASS, H7 PASS (Dec 24, 2026).
- No reruns, no historical artifact regeneration, no acceptance changes are authorized by this provenance layer.

## What This Does Not Claim

- This provenance package does not make the experiment independently reproducible externally.
- It does not validate any new implementation.
- It does not modify the acceptance baseline.
- It does not authorize any reruns or new experiments.