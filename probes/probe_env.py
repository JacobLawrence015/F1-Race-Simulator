"""Stage 0 environment probe (throwaway, not production code).

Run from the project folder in PowerShell:

    python probes/probe_env.py

It only reads and reports. It writes one small temporary file to test Parquet and deletes it.
Uses the standard library plus whatever packages happen to be installed.
"""
from __future__ import annotations

import importlib
import multiprocessing as mp
import os
import platform
import sys
import tempfile
from pathlib import Path

# Packages the project expects to use (import name, why).
PACKAGES = [
    ("numpy", "arrays, random streams"),
    ("pandas", "tables"),
    ("pyarrow", "Parquet storage (fixed requirement)"),
    ("scipy", "optimisation, statistics"),
    ("matplotlib", "graphs"),
    ("openpyxl", "XLSX import/export"),
    ("yaml", "YAML config (PyYAML)"),
    ("requests", "HTTP client"),
    ("pytest", "tests"),
    ("fastf1", "optional data source (needs F1TV for most data since v3.9.0)"),
    ("numba", "optional, only if profiling justifies it"),
]


def _square_sum(n: int) -> int:
    """Worker function: must be importable at module level for the Windows 'spawn' start method."""
    return sum(i * i for i in range(n))


def _draws(index: int) -> list[float]:
    """Random draws that depend only on (master seed, index), never on which worker runs them."""
    import numpy as np

    rng = np.random.default_rng(np.random.SeedSequence(2026, spawn_key=(index,)))
    return rng.standard_normal(3).tolist()


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    print("=== Python ===")
    print("version      :", sys.version.replace("\n", " "))
    print("executable   :", sys.executable)
    print("platform     :", platform.platform())
    print("machine      :", platform.machine())
    print("cpu count    :", os.cpu_count())
    print("in a venv    :", sys.prefix != sys.base_prefix, f"(prefix={sys.prefix})")
    print("default enc. :", sys.getdefaultencoding(), "/ stdout:", getattr(sys.stdout, "encoding", "?"))
    print("mp start     :", mp.get_start_method(allow_none=True) or "(default)", "| available:", mp.get_all_start_methods())

    print("\n=== Packages ===")
    present: dict[str, bool] = {}
    for name, why in PACKAGES:
        try:
            module = importlib.import_module(name)
            version = getattr(module, "__version__", "?")
            present[name] = True
            print(f"{name:<11} {version:<12} OK       {why}")
        except Exception as exc:  # report, never hide
            present[name] = False
            print(f"{name:<11} {'-':<12} MISSING  {why}  [{type(exc).__name__}: {exc}]")

    print("\n=== Parquet round trip (pyarrow) ===")
    if present.get("pyarrow") and present.get("pandas"):
        import pandas as pd

        frame = pd.DataFrame({"lap": [1, 2, 3], "lap_time_s": [91.2, None, 90.7], "driver": ["LEC", "HAM", "LEC"]})
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "probe.parquet"
            frame.to_parquet(path, engine="pyarrow")
            back = pd.read_parquet(path, engine="pyarrow")
        # Compare values, not dtypes: string columns can legitimately come back with a different dtype.
        same = (
            list(back.columns) == list(frame.columns)
            and back["lap"].tolist() == [1, 2, 3]
            and back["driver"].tolist() == ["LEC", "HAM", "LEC"]
            and back["lap_time_s"].iloc[[0, 2]].tolist() == [91.2, 90.7]
        )
        missing_kept = bool(back["lap_time_s"].isna().iloc[1])
        print("round trip values identical:", same, "| missing value stays missing (not 0):", missing_kept)
    else:
        print("NOT RUN (pyarrow and/or pandas missing)")

    print("\n=== Multiprocessing with the 'spawn' start method (what Windows uses) ===")
    try:
        ctx = mp.get_context("spawn")
        with ctx.Pool(2) as pool:
            got = pool.map(_square_sum, [10, 100, 1000])
        print("pool result:", got, "| correct:", got == [285, 328350, 332833500])
    except Exception as exc:
        print("FAILED:", type(exc).__name__, exc)

    print("\n=== Same random numbers whatever the number of workers ===")
    if present.get("numpy"):
        try:
            ctx = mp.get_context("spawn")
            serial = [_draws(i) for i in range(6)]
            with ctx.Pool(1) as pool:
                one = pool.map(_draws, range(6))
            with ctx.Pool(3) as pool:
                three = pool.map(_draws, range(6))
            print("serial == 1 worker == 3 workers:", serial == one == three)
        except Exception as exc:
            print("FAILED:", type(exc).__name__, exc)
    else:
        print("NOT RUN (numpy missing)")

    print("\nDone. Paste everything above back into the chat.")
    return 0


if __name__ == "__main__":  # required on Windows: child processes re-import this file
    raise SystemExit(main())
