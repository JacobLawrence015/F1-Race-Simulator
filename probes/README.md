# Stage 0 probe scripts (throwaway)

> **Stage 0b (2026-11-10):** `probe_env.py`, `probe_sources.py`, `check_design_facts.py` and `bench_skeleton_loop.py` were run on the Windows machine with Python 3.15.2. Every check passed, and the source probe got 30 of 30 HTTP 200 responses. `probe_fastf1.py` was not run (FastF1 is optional, P-001). Results are in `docs/LOG.md`, session 2. The table below describes the Stage 0 state.

These are not part of the simulator. They exist because the assistant that wrote Stage 0 could read and write files in this folder but could not run anything on this computer, and its own workspace had no internet access from the shell and could not install `pyarrow` or `fastf1`. Running them here closes the gaps marked **NOT RUN** in `docs/STAGE0_ENVIRONMENT.md` and `docs/STAGE0_DATA_SOURCES.md`.

Run them in PowerShell from the project folder. Paste the printed output back into the chat.

```powershell
cd C:\Users\jacob\PycharmProjects\F1RaceSimulator

# 1. Which Python is this, which packages are present, does Parquet and multiprocessing work?
python --version
python probes\probe_env.py

# 2. What do OpenF1 and Jolpica really return for a finished 2026 weekend? (about 3 minutes, ~30 requests)
python probes\probe_sources.py
python probes\probe_sources.py --meeting-key 1296 --round 17     # optional: Singapore, a sprint weekend

# Optional: re-run the two checks behind claims in docs/DECISIONS.md (both need numpy)
python probes\check_design_facts.py
python probes\bench_skeleton_loop.py

# 3. Optional, only if you want to evaluate FastF1 (it now needs an F1TV subscription for most data)
python probes\probe_fastf1.py
python probes\probe_fastf1.py --load
```

If the project uses `uv`, put `uv run` in front, for example `uv run python probes\probe_env.py`.

| Script | Needs | Tested by the assistant |
|---|---|---|
| `probe_env.py` | Python 3.10+ only | Run on Linux, Python 3.13.18: completed, exit code 0. The Parquet section printed NOT RUN there because `pyarrow` was absent. Not run on Windows. |
| `probe_sources.py` | Python 3.10+ only, internet | Run end to end against a local stand-in server (29 requests, including a throttled request that was retried and a failing endpoint that was reported). **Not run against the real OpenF1 or Jolpica servers.** |
| `probe_fastf1.py` | `fastf1` installed, internet | **NOT RUN.** Syntax-checked only. |
| `check_design_facts.py` | numpy | Run on Linux: random-stream identity `True`; computed São Paulo 2026 grid matches the FIA grid in 22 of 22 positions. |
| `bench_skeleton_loop.py` | numpy | Run on Linux eight times: 0.8 to 1.1 ms per simple race in one process. Indicative only; uses invented numbers. |

`probe_sources.py` saves every raw response under `probes\out\` and reuses it on the next run, so repeating a run costs no extra requests. Delete that folder to force a fresh download. The folder is git-ignored.

Delete this whole `probes` folder once Stage 2 has real data adapters.
