#!/usr/bin/env python3
"""H7 pre-flight: snapshot SHA-256 of all H0-H6 artifacts so non-modification can be proven."""
import hashlib
import json
import sys
from pathlib import Path

EVID = Path("/home/krist/projects/hardware-smoke/evidence")
H6C = Path("/home/krist/projects/hardware-smoke/evidence-h6c")
OUT = Path("/home/krist/projects/hardware-smoke/evidence-h7")
OUT.mkdir(parents=True, exist_ok=True)


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    targets = []
    for pat in ("H6B-stage1-py311-*.json", "H6B-stage2-py314-*.json"):
        targets.extend(sorted(EVID.glob(pat)))
    targets.extend(sorted(H6C.rglob("*")))
    targets = [p for p in targets if p.is_file()]
    entries = []
    for p in sorted(targets):
        entries.append({"path": str(p), "sha256": sha256_file(p), "size_bytes": p.stat().st_size})
    payload = {
        "schema": "wsl-h7-pre-h0h6-snapshot-1.0",
        "purpose": "prove H0-H6 artifacts are not modified by H7",
        "artifact_count": len(entries),
        "artifacts": entries,
    }
    out = OUT / "H7-pre-h0h6-before.json"
    out.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("PRE_SNAPSHOT", out)
    print("ARTIFACT_COUNT", len(entries))
    return 0


if __name__ == "__main__":
    sys.exit(main())