#!/usr/bin/env python3
"""Verify H6b source hashes recorded in artifacts vs bf2d342 manifest, and repo cleanliness."""
import glob
import hashlib
import json
import os
import subprocess
import sys

EVID = "/home/krist/projects/hardware-smoke/evidence"
EXPECTED = {
    "quantumlab/solvers/split_operator.py": "b56ad47525649e513637040d815596ae634a74748f9a44a3e0a74910ce074f7a",
    "quantumlab/solvers/split_step_1d.py": "05a71516317d0695d259092675bb9f28f7ba134809ff4866ed8dae62e602eca5",
    "quantumlab/solvers/split_step_2d.py": "824677604bb9d934974f4e1b30aecef2993caf1fbdc8ac05f56a312cb30edd12",
    "quantumlab/solvers/split_step_3d.py": "189b242eee9485c58b1ea7297a5ba974c5136225b312f92ede91b35797ed378a",
    "quantumlab/solvers/split_step_3d_gpu.py": "817c6bcb0b1bde96219377fd36355ceedd5cb635d2f8579aeaf4ff7db4ad2640",
}


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    ok = True
    arts = sorted(f for f in glob.glob(os.path.join(EVID, "H6B-*.json")) if not f.endswith(".manifest.json"))
    for art in arts:
        d = json.load(open(art))
        print("\n==", os.path.basename(art), "| status:", d.get("status"))
        hashes = d.get("source_identity", {}).get("file_sha256", {})
        for rel, want in EXPECTED.items():
            got = hashes.get(rel)
            if got is None:
                print("NOT-EXERCISED", rel, "| not in this artifact's recorded manifest")
                continue
            good = got == want
            ok &= good
            print(("MATCH" if good else "MISMATCH"), "recorded", rel, got)
        missing = [k for k in hashes if k not in EXPECTED]
        if missing:
            print("recorded extra files:", missing)
    # ql-baseline untouched?
    r = subprocess.run(["git", "-C", "/home/krist/ql-baseline", "status", "--porcelain"], capture_output=True, text=True)
    clean = r.stdout.strip() == ""
    print("\nql-baseline clean:", clean, "| HEAD:", subprocess.run(
        ["git", "-C", "/home/krist/ql-baseline", "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip())
    ok &= clean
    # isolated copy key files (post-run) still match; unexercised 1d/2d verified on disk in both trees
    iso = "/home/krist/projects/hardware-smoke/h6b_isolated"
    for rel, want in EXPECTED.items():
        recorded = None
        for art in arts:
            d = json.load(open(art))
            if rel in d.get("source_identity", {}).get("file_sha256", {}):
                recorded = d["source_identity"]["file_sha256"][rel]
        iso_got = sha256_file(os.path.join(iso, rel))
        base_got = sha256_file(os.path.join("/home/krist/ql-baseline", rel))
        good_iso = iso_got == want
        good_base = base_got == want
        ok &= good_iso and good_base
        if recorded is None:
            print("NOT-EXERCISED", rel, "| isolated", "MATCH" if good_iso else "MISMATCH",
                  "| ql-baseline", "MATCH" if good_base else "MISMATCH")
        else:
            good_rec = recorded == want
            ok &= good_rec
            print(("MATCH" if good_rec else "MISMATCH"), "recorded", rel, recorded)
    print("\nOVERALL", "PASS" if ok else "FAIL")
    return 0 if ok else 2


if __name__ == "__main__":
    sys.exit(main())