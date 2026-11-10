# Session log

One entry per session, newest last. Each entry: what was done, test results, open issues, next step.

---

## Session 1 · 2026-11-10 · Stage 0: discovery and design

**Scope:** Stage 0 only. No production code.

### Done

- Read the project folder and reviewed the code already in it. Nothing existing was changed.
- Checked the assistant's own workspace and what it can and cannot run.
- Confirmed the FIA regulations index and the full 2026 issue history. Read Section A Issue 03, Section B Issue 09 and Section C Issue 21 for the rules the simulator needs, and compared Articles C5.2 and C5.12 across Section C Issues 16, 17 and 21.
- Queried OpenF1 (15 requests) and Jolpica (7 requests) for the 2026 São Paulo Grand Prix through a web-fetch tool. Read the FIA Final Starting Grid for that race and the FIA Circuit Map for Canada.
- Checked PyPI for Windows wheels on Python 3.15.
- Wrote the Stage 0 documents and five throwaway probe scripts.

### Files created

`docs/`: `SPEC.md`, `CONTRACTS.md`, `DECISIONS.md`, `LOG.md`, `REGULATIONS.md`, `MODEL_PERFORMANCE.md`, `ARCHITECTURE.md`, `MATHS.md`, `TESTING.md`, `MIN_DATA.md`, `RISKS.md`, `STAGE_PLAN.md`, `STAGE0_ENVIRONMENT.md`, `STAGE0_DATA_SOURCES.md`.

`probes/`: `README.md`, `.gitignore`, `probe_env.py`, `probe_sources.py`, `probe_fastf1.py`, `check_design_facts.py`, `bench_skeleton_loop.py`.

### Evidence

All commands below were run in the assistant's Linux workspace (Python 3.13.18, NumPy 2.5.3). **Nothing was run on the Windows machine.**

| Command | Result |
|---|---|
| `pytest` | **NOT RUN.** There is no test suite in Stage 0 |
| `sha256sum docs/SPEC.md` against the uploaded brief | Identical: `10793f37…23b5c`; `cmp` reports no difference |
| `python3 probes/probe_env.py` | Completed, exit code 0. Spawned worker pool correct. Same random draws for serial, 1 worker and 3 workers: `True`. Parquet section: NOT RUN (`pyarrow` absent) |
| `python3 probes/probe_sources.py` against a local stand-in server | 29 requests logged: 27 returned data (one of them on the retry after an HTTP 429), 1 was the throttled attempt, and 1 endpoint failed on purpose (HTTP 500) and was reported as "NO DATA". Exit code 0. A second run was served from the cache. With nothing reachable: every request logged as an error, exit code 1 |
| `python3 probes/probe_sources.py` against the real services | **NOT RUN** (no internet from code in the workspace) |
| `python3 probes/probe_fastf1.py` | **NOT RUN** beyond its first check: it printed "fastf1 is not installed" and exited with code 1 |
| `python3 -m py_compile probes/*.py` | No errors, five files |
| `python3 probes/check_design_facts.py` | `spawn()[i] == SeedSequence(master, spawn_key=(i,)): True`; `named stream unaffected by other streams being drawn: True`; `match: True (22/22 positions)` for the 2026 São Paulo grid |
| `python3 probes/bench_skeleton_loop.py`, eight runs | 0.82 to 1.14 ms per race, single process; `same seed identical: True` |
| `python3 main.py` (existing code, copied to a scratch folder) | Printed 22 finishing positions; same seed gave the same result |
| `python3 -m py_compile Race_simulator.py` (existing code) | `SyntaxError` at line 4 |

### Findings that differ from the brief

1. **FastF1 needs a paid F1TV account for most features** since v3.9.0 (24 October 2026).
2. **The assistant cannot run code on the Windows machine**, and its own workspace lacks `pyarrow`, `fastf1` and internet access from code.
3. **The project folder is not empty:** an earlier 393-line simulator is there, and its `.venv` is on Python 3.14, not 3.15.2.
4. **The 2026 calendar has 23 races.** The Bahrain Grand Prix was reinstated at Sepang (2–4 October). Twenty are complete.
5. **Energy limits per event are not in the regulations.** The FIA issues them to teams before each event; only the circuit map with zone positions was found in public.
6. **No public telemetry channel shows active-aero or battery state.** OpenF1's `drs` field is empty in 2026.

### Open issues

- Nine proposals await approval: P-001 to P-009 (`DECISIONS.md`, summarised in `STAGE_PLAN.md`).
- Seven regulation values to check by eye (`REGULATIONS.md` section 7).
- Eleven unknowns with a named way to resolve each (`RISKS.md`).
- The probe scripts have not been run on Windows or against the live services.
- Nothing has been committed to git.

### Next step

Wait for approval of the design and answers to P-001 to P-009. Then Stage 0b (run the probes on Windows, close the open checks), then Stage 1.

### Checkpoint outcome (2026-11-10, same session)

- The user approved **all nine proposals, P-001 to P-009, as recommended**, and chose **option C** for P-002: work continues in Claude Code on the Windows machine.
- `DECISIONS.md` statuses updated; the approved notes were appended to `SPEC.md` (the brief's own text is unchanged).
- Still open: the probes have not been run on Windows or against the live services; seven regulation values to check by eye; nothing committed to git.

**Next step for the next session:** Stage 0b. Run `probes/probe_env.py` and `probes/probe_sources.py` on Windows and record the results here; confirm the six core packages install on the chosen Python; commit `docs/` and `probes/`. Then Stage 1, starting with P-003 (move the old scripts to `legacy/`) and P-006 (freeze raw 2026 timing data once the skeleton works).

---

## Session 2 · 2026-11-10 · Stage 0b, then Stage 1

**Scope:** Stage 0b (close the Stage 0 NOT RUN items on the Windows machine, commit the design), then Stage 1 (walking skeleton). First session run in Claude Code on the Windows machine (P-002, option C).

**Start-of-session test suite:** NOT RUN. There is no test suite yet; the first tests are written in Stage 1.

### Stage 0b: done

All commands run on the Windows machine (Windows 11 10.0.26200, 12 logical CPUs, AMD64), from the project folder.

| Command | Result |
|---|---|
| `python --version` | `Python 3.14.7` (`C:\Users\jacob\AppData\Local\Programs\Python\Python314\python.exe`). **The plain `python` command is 3.14.7, not 3.15.2** |
| `py --list` | `-V:3.15 *` Python 3.15.2 (default for `py`), 3.14, Astral CPython 3.14.7 |
| `uv --version`; `git --version` | uv 0.12.5; git 2.55.0.windows.4 |
| `uv run --no-project --python 3.15 --with numpy --with pandas --with pyarrow --with scipy --with matplotlib python -I probes\probe_env.py` | Exit code 0. Python 3.15.2 (MSC v.1951, AMD64). **numpy 2.5.4, pandas 3.1.1, pyarrow 26.0.1, scipy 1.18.1, matplotlib 3.11.2 all installed from binary wheels** (14 packages, no compiler, no source build). Parquet round trip identical, missing value stays missing: `True`. Spawn pool correct: `True`. Same random draws serial, 1 worker, 3 workers: `True`. Only start method available: `spawn` |
| `py -3.15 -I probes\probe_sources.py --out probes\out\stage0b_live` | Exit code 0. **30 requests, 30 HTTP 200, 0 failures**, run at 2026-11-10T22:34:59Z, 51.6 h after the São Paulo race ended. Output saved to `probes\out\stage0b_live_stdout.txt` (git-ignored) |
| `uv run --no-project --python 3.15 --with numpy python -I probes\check_design_facts.py` | `spawn()[i] == SeedSequence(master, spawn_key=(i,)): True`; `named stream unaffected: True`; São Paulo 2026 computed grid `match: True (22/22 positions)` |
| `uv run --no-project --python 3.15 --with numpy python -I probes\bench_skeleton_loop.py`, two runs | 0.90 and 0.86 ms per simple race, single process; `same seed identical: True` |
| `probes\probe_fastf1.py` | NOT RUN. FastF1 is optional (P-001) and would need an F1TV account |

**What the live source probe added to the Stage 0 report** (`STAGE0_DATA_SOURCES.md`):

- An earlier run of `probe_sources.py` had already filled `probes\out\` at 22:28 UTC today; it was not recorded in this log. The live run above wrote to a separate folder so it could not be served from that cache. All 30 responses were **byte-identical** to the earlier run.
- **Rate limits (A-06):** neither OpenF1 nor Jolpica sent any rate-limit or `Retry-After` header on any of the 30 responses. A-06 stays an assumption.
- **OpenF1 race session 11412:** `laps` 1,437 records (Jolpica: 1,435 lap entries); `lap_duration` missing on 2, `i1_speed` on 215, `st_speed` on 122. `intervals` 29,368 records, 4.2 MB, `interval` and `gap_to_leader` mix numbers and text. `position` 576. `drivers.country_code` is already empty for all 22 drivers (deprecated field). `session_result`: 1 DNF, 1 DNS, `duration` missing for 14 (lapped or not running). `race_control` 212: no Safety Car, VSC or red flag in this race; Low Grip and Overtake messages present; "RISK OF RAIN FOR THE F1 RACE IS 80%" at 16:48:23Z (P-007's example); 4 penalty messages. `weather` 160 samples, `rainfall` = 1 in 7. `pit` 58: `lane_duration` 23.35 to 39.77 s, median 24.46 s; `stop_duration` present in 53, median 3.1 s.
- **Tyre age (R-09, U-08):** `tyre_age_at_start` is 0 in 79 of 80 race stints, but non-zero in 54 of 98 (FP1), 44 of 91 (FP2) and 16 of 82 (Qualifying) stints. So the field is populated; whether the race zeros are true (new sets) is still to be cross-checked in Stage 2.
- **Qualifying was wet:** its stints were `WET` (51) and `INTERMEDIATE` (31).
- **Telemetry:** `car_data` and `location` sample spacing 0.24 s (median); `drs` null in all 454 records; no energy, state-of-charge, Overtake, Boost or wing-position field.
- **MultiViewer circuit API (U-04): reachable from this machine** (the Stage 0 fetch tool was refused). It returns 15 corners with track positions, 16 marshal sectors and lights, a candidate lap, and a `pitLoss` block (`normal` 21.84, `sc` 14.16, `vsc` 15.05 for São Paulo). These pit-loss figures are a third-party estimate (status `from secondary source`), usable as a cross-check for M-11.
- **Jolpica:** 23 races in `2026.json`; sprint fields absent for 17 rounds; driver standings list 25 drivers (substitutes included); constructor standings 11.

**Decision recorded:** D-018 (the project runs on Python 3.15.2 through a uv-managed `.venv`; the plain `python` command is 3.14.7).

**Commit:** `docs/` and `probes/` committed as the repository's first commit (the hash is in the Stage 1 section below). `probes/out/` stays git-ignored, so no downloaded data is in git (R-16).
