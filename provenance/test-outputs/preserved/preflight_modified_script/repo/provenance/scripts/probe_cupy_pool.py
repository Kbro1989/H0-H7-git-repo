#!/usr/bin/env python3
"""Probe CuPy pool/runtime introspection fields available in a given interpreter."""
import sys

import cupy as cp


def main():
    print("python", sys.version.split()[0])
    print("executable", sys.executable)
    print("cupy", cp.__version__)
    print("cuda_runtime_int", cp.cuda.runtime.runtimeGetVersion())
    print("cuda_driver_int", cp.cuda.runtime.driverGetVersion())
    pool = cp.get_default_memory_pool()
    print("pool_has_get_status", hasattr(pool, "get_status"))
    try:
        print("pool_status", pool.get_status())
    except Exception as exc:
        print("pool_status_error", type(exc).__name__, str(exc))
    try:
        print("pool_summary", cp.get_memory_pool_summary())
    except Exception as exc:
        print("pool_summary_error", type(exc).__name__, str(exc))
    free, total = cp.cuda.runtime.memGetInfo()
    print("mem_get_info", int(free), int(total))
    print("device_count", cp.cuda.runtime.getDeviceCount())
    props = cp.cuda.runtime.getDeviceProperties(0)
    name = props["name"]
    if isinstance(name, (bytes, bytearray)):
        name = name.decode(errors="replace")
    print("gpu", name, props["major"], props["minor"])


if __name__ == "__main__":
    main()