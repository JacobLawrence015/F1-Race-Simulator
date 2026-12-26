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

**Commit:** `docs/` and `probes/` committed as the repository's first commit, `a36d70d`, on `master`. `probes/out/` stays git-ignored, so no downloaded data is in git (R-16).

### Stage 1: walking skeleton (at checkpoint)

**Built:**
- **Housekeeping (P-003).**
  - The five old scripts moved to `legacy/`.
  - The `tracks.py` priors copied to `f1sim/config/priors/overtaking_user_supplied.yaml`, mapped to Jolpica circuit IDs. Sepang has no entry.
  - New `pyproject.toml` with every dependency pinned (numpy 2.5.4, pandas 3.1.1, pyarrow 26.0.1, scipy 1.18.1, matplotlib 3.11.2, openpyxl 3.1.5, PyYAML 6.0.3, requests 2.34.2; pytest 9.2.0 for development), plus `uv.lock`, `.python-version` (3.15), a root `.gitignore`, and the `.venv` rebuilt on Python 3.15.2.
- **Parameters with provenance** (`models/params.py`) and the **three configuration layers** with `--set` overrides (`config/layers.py`, `config/defaults.yaml`).
- **Effective-dated regulations** (`config/regulations_loader.py`, `config/regulations/2026/*.yaml`): points, race distance and time limits, classification, the two-specification tyre rule, four energy rules (EN-07 really changes at Miami) and the issue history.
- **Engine** (`engine/race.py`, `engine/integrity.py`):
  - full grid, lap by lap;
  - base pace, linear degradation, fuel mass effect, lap-time noise and fixed pit loss;
  - one logistic pass attempt per lap when a car closes within the minimum gap;
  - chequered-flag and lapped-car handling, classification, points and the tyre-rule disqualification;
  - time-loss attribution that sums exactly to each lap time;
  - the ten integrity checks after every race.
- **Random-number addresses** (`models/seeding.py`).
- **Race assembly** (`experiments/assemble.py`).
- **Monte Carlo runner** with spawn workers (`experiments/runner.py`).
- **Storage**: a JSON manifest, `inputs.json` and Parquet tables (`experiments/storage.py`, `experiments/experiment.py`), with `reproduce_race`.
- **Terminal summary** with Wilson and t intervals (`reporting/`).
- **CLI** (`cli/main.py`): `simulate`, `params show/diff`, `experiments list/reproduce`, and stubs for the planned commands.
- **Synthetic demo dataset** and its generator (`demo/`).

**Decisions recorded:** D-019 (PyYAML built as pure Python), D-020 (demo dataset and the median rule), D-021 (worker count), D-022 (Stage 1 implementation choices), D-023 (P-003 carried out), D-024 (first regression reference). A-06 updated. `CONTRACTS.md` raised to version 1 to match the code. ARCHITECTURE, TESTING, STAGE_PLAN, RISKS (U-01, U-02, U-04 resolved; R-03 closed; R-14 updated; R-21 added), REGULATIONS section 8 and `probes/README.md` updated.

**Problem met and solved:** `uv sync` stopped with "Microsoft Visual C++ 14.0 or greater is required". PyYAML 6.0.3 has no Windows wheel for Python 3.15, so uv built it from source. `pyproject.toml` now builds PyYAML's pure-Python version, which needs no compiler (D-019). This corrects D-009's claim that nothing needs a compiler.

**Evidence** (Windows 11, Python 3.15.2, PowerShell, project folder):

| Command | Result |
|---|---|
| `uv run pytest -q` | **78 passed** in 13.39 s, exit code 0. Nothing skipped |
| `uv run f1sim simulate --demo -n 1000 --seed 2026` | Exit code 0. **Wall time 5.27 s** (`Measure-Command`) including start-up: simulate 2.12 s (4 workers, auto), tabulate 0.16 s, store 0.69 s. **Integrity: 1000/1000 races passed every check.** Stored as `data\experiments\20261111T112649Z-demo-71bfec92` (about 72 MB, 67 MB of it the lap table) |
| Same command, `--workers 1`, `4` and `8` | simulate 5.58 s, 2.29 s and 1.95 s; **identical result hashes for all 1,000 races** in the three runs |
| `uv run f1sim experiments reproduce 20261111T112649Z-demo --sim 417` | `match: the race was reproduced exactly` (stored and reproduced hash `99057cf8…4fa893`) |
| `uv run python -m tests.test_regression --write` | First regression reference: `win32|python 3.15.2|numpy 2.5.4`, hash `bb17d7cf…88d3f` (D-024) |
| `uv run f1sim optimise` | Prints that it arrives in Stage 6; exit code 1, as designed |

**Done criteria (brief section 17, Stage 1):** `f1sim simulate --demo -n 1000` runs end to end on Windows: met. Determinism and single-race reproduction tests pass: met. Integrity checks pass: met. Run time recorded: met (above; performance budget 15 s for 1,000 single-worker simulations, `tests/test_performance.py`).

**Open issues:**
- Stage 1 is **not committed**. You asked only for `docs/` and `probes/` to be committed; so manifests show `code_dirty: true` until the code is committed.
- A stored 1,000-simulation experiment takes about 72 MB (R-21). Reconsider in Stage 7; changing the stored format needs your approval.
- Still open from Stage 0: the seven regulation values to check by eye (REGULATIONS.md section 7). A-01 to A-07 remain assumptions.
- The demo's numbers are synthetic. Leclerc's and Hamilton's demo results reflect random draws and the median rule, not evidence (D-020).
- **Not modelled yet, by design:** segment-level times, energy, Safety Car and VSC, red flags, incidents, failures, weather, strategy policies, pit-stop variation, team orders. The summary says "not modelled in Stage 1" for retirements; it never shows 0%.

**Next step:** on your "continue", Stage 1b: a minimal resumable downloader that freezes the raw OpenF1 and Jolpica timing data for every completed 2026 session (P-006), then Stage 2.

**Checkpoint outcome (2026-11-11):** the user said "continue". The question of whether to commit the Stage 1 code was not answered, so nothing was committed.

### Stage 1b: raw 2026 timing data frozen (at checkpoint)

**Start of work:** `uv run pytest -q`: 78 passed.

**Built** (D-025):
- `f1sim/data/raw_cache.py`: every response kept byte for byte, gzip-compressed, with a SHA-256 sidecar. Writes are atomic, entries are never overwritten, and calendars are kept as dated versions.
- `f1sim/data/http.py`: one polite fetcher per source, with fixed spacing, HTTP 429 and `Retry-After`, and retries. The network layer is injectable, so tests use a fake.
- `f1sim/data/sources/openf1.py` and `jolpica.py`: plans for every completed session and round.
- `f1sim/data/freeze.py`: online, offline and dry-run modes; an index file with a content hash.
- CLI: `f1sim data freeze` and `f1sim data verify`.
- New error `SourceError` (exit code 9).
- `f1sim/paths.py`, which now holds `default_data_dir`.
- `tests/test_data_freeze.py`: 12 tests. None touches the network.

**The plan, from the live calendars at 2026-11-11T12:13Z:**
- **OpenF1, 920 requests:** 106 completed sessions (two pre-season tests of three days each, plus 20 Grands Prix of five sessions each; 26 are races or sprints) at 8 timing endpoints each, plus `intervals` and `overtakes` for the 26, plus 20 starting grids.
- **Jolpica, 89 logical requests, 317 pages:** rounds 1 to 20, with sprints at rounds 2, 4, 5, 9, 12 and 17.
- **Excluded:** the cancelled Bahrain (April) and Saudi Arabian meetings. The Bahrain Grand Prix held at Sepang is included.

**Evidence** (Windows 11, Python 3.15.2, PowerShell, project folder):

| Command | Result |
|---|---|
| `uv run f1sim data freeze --dry-run` | Plan as above; only the calendars were fetched |
| `uv run f1sim data freeze` | Exit code 0, 12:13:03Z to 12:52:41Z (**39.6 min**). OpenF1: 920 entries, 922 requests sent, **0 failed, 0 throttled (HTTP 429)**, 72 "no results" answers, all from the `pit` endpoint in sessions without recorded stops. Jolpica: 317 pages, 318 requests, 0 failed, 0 throttled. Content hash `7a29dff1…7b9335`. Index `data\raw\freeze\2026-20261111T121303Z-online.json` |
| `uv run f1sim data verify` | `checked 1243 cached responses … all hashes match` (920 + 317 + 6 calendar versions) |
| Network blocked (`HTTPS_PROXY` and `HTTP_PROXY` pointed at `127.0.0.1:9`); control request | Fails with `NewConnectionError`, so the block works |
| Same blocked network: `.venv\Scripts\f1sim.exe data freeze --offline` | Exit code 0, **0 requests sent, complete**, content hash `7a29dff1…7b9335`, identical to the online run |
| `uv run pytest -q` | **90 passed**, exit code 0 |

**Size:** 131.0 MB of OpenF1 JSON and 2.2 MB of Jolpica JSON, uncompressed; 15 MB and 1.9 MB on disk. All under `data/raw/`, which is git-ignored.

**Done criteria (STAGE_PLAN, Stage 1b):** every completed session's timing data is cached and hashed: met. A rerun works offline: met. That covers rounds 1 to 20 and all pre-season testing.

**Holdout (P-005):** rounds 10, 14 and 18 were frozen like the rest. Only counts, sizes and hashes were looked at; none of their race data was viewed.

**Open issues:**
- **Rounds 21 to 23** (Las Vegas 22 November, Qatar 29 November, Abu Dhabi 6 December) are not frozen yet. Running `uv run f1sim data freeze` again about 24 hours after each race adds them and fetches nothing else. They are holdout races.
- **Publication delay (U-05)** is still unmeasured. A run of `uv run f1sim data freeze --min-age-hours 1` shortly after a Las Vegas session would show when data first appears.
- **Rate limits (A-06):** neither source sent rate-limit headers, so the spacing remains an assumption. It caused no throttling.
- **Not frozen:** telemetry (Stage 4), pre-2026 history (Stage 2, P-004), FIA documents (Stage 2).
- **Nothing committed:** the Stage 1 and Stage 1b code is still uncommitted.

**Next step:** on your "continue", Stage 2 (data acquisition). The first job is turning the frozen raw data into validated tables with provenance and `available_from`; then `DataView(as_of)` with the leakage test, the crosswalk, snapshots, the computed and official grids, and the file importer.

**Checkpoint outcome (2026-11-11):** the user said "continue" (typed "contunue"). The commit question was again not answered, so nothing was committed.

### Stage 2a: processed tables, crosswalk, snapshots and DataView (at checkpoint)

Stage 2 is split into 2a, 2b and 2c (D-029).

**Start of work:** `uv run pytest -q` gave **1 failed, 89 passed** in 33.47 s. I printed only the summary line, so the failing test's name was lost, and a rerun passed (90 passed). Diagnosis:
- The suite normally takes 13 to 20 s, so this run was unusually slow.
- The only timing-dependent test is the performance test (1,000 simulations, 15 s budget).
- Identical runs of that workload took 11.4 to 13.3 s at the time, against 5.6 s in the morning and 6.5 to 7.7 s soon after. A code-independent micro-benchmark was unchanged (0.80 ms against 0.86 to 0.90 ms), so the CPU was being held back on sustained work.
- **Most likely the performance test failed. That is inferred, not confirmed.**

The budget was raised to 30 s, about 2.3 times the slowest time seen (`tests/test_performance.py` says why). Then three full runs with failures printed by name: 90 passed each time.

**Run time on this laptop varies by up to about 2.5 times within an hour.** Run times in reports are quoted as observed, with that caveat.

**Built:**
- `f1sim/data/schema.py`: table definitions and validation.
- `f1sim/data/crosswalk.py`: events, drivers and teams.
- `f1sim/data/normalise.py`: raw cache to tables, unit conversion, cross-checks.
- `f1sim/data/snapshot.py` and `f1sim/data/asof.py` (`DataView`).
- `f1sim/config/source_priority.yaml` and `f1sim/config/holdout.yaml`.
- `f1sim/cli/data_commands.py`: `event list/show`, `data snapshot/fetch/status`.
- `run_freeze` gained a `select` filter for single-event fetches.
- `code_version` moved to `f1sim/paths.py`.
- `tests/test_data_layer.py`: 34 tests; the integration ones read the local raw cache, skip with a reason when it is absent, and use only rounds 4 and 20.

**Findings from the real data** (no holdout results viewed):
- **Miami race start (D-026).** Jolpica says 20:00 UTC; OpenF1 says 17:00 and the race's timing data starts at 17:04. With the Stage 0 source priority, a Miami backtest would have used race data. Fixed: OpenF1 first, and the earlier start whenever they differ.
- **Crosswalk.** Every OpenF1 driver mapped: 17 practice stand-in numbers by permanent number or family name, and car 46 in Barcelona FP1 by its season-unique number. One record naming car 236 (Mexico City FP3 pit data) was left out as impossible. 11 OpenF1 team names map to 11 constructors.
- **Cross-checks:**
  - Race classification: Jolpica and OpenF1 differ once in 26 race-type sessions (one `laps_completed`).
  - Pit-lane time: 220 stops differ by more than 2 ms, with a median of 0.05 s, 99% within 0.1 s, and one of 3.7 s. 15 stops appear in Jolpica only.
  - Lap times: 439 differ, of which 429 are lap 1; the two sources time lap 1 differently. Of the other 10, 9 differ by 0.05 to 0.93 s and one by 174 s.
- **Issues logged (39):** 24 weather zeros stored as missing; 12 laps whose sector times do not add up to the lap time; 2 impossible car numbers; 1 number mapped by the season rule.

**Evidence** (Windows 11, Python 3.15.2, PowerShell):

| Command | Result |
|---|---|
| `uv run f1sim data snapshot` | Snapshot built in about 7 s: events 23, sessions 115, entries 2,199, laps 59,537, stints 8,194, pit_stops 1,757, race_control 9,375, weather 9,980, results 572, qualifying 435, lap_positions 23,539, positions 70,226, intervals 572,092, overtakes 5,627; 676 discrepancies, 39 issues. 9.4 MB on disk |
| `uv run f1sim event list` | 23 events; rounds 1 to 20 completed; holdout rounds 10, 14 and 18 flagged |
| `uv run f1sim event show 2026-20-interlagos` | 5 sessions with 22 entries each, R 1,437 laps, 22 results, Q 22 qualifying rows (counts only) |
| `uv run f1sim data fetch 2026-20-interlagos` | Exit code 0. Planned 43 OpenF1 and 7 Jolpica requests (21 pages), all already cached; snapshot `2026@20261111T134954Z-50b12a8b` |
| Network blocked (`HTTPS_PROXY`, `HTTP_PROXY` at `127.0.0.1:9`): `.venv\Scripts\f1sim.exe data fetch 2026-20-interlagos --offline` | Exit code 0, **same content hash** `50b12a8b…` |
| `uv run pytest -q` | **124 passed**, exit code 0 |

**Leakage test** (`tests/test_data_layer.py`): with `as_of` set to the São Paulo race start, the race's laps, stints, pit stops, results, lap positions, positions, intervals and overtakes all raise `LeakageError`. Qualifying data, and the 16:48 "RISK OF RAIN FOR THE F1 RACE IS 80%" notice, are readable. `completed` and the race's actual end read as missing.

**Done criteria (brief 17, Stage 2, the parts in 2a):**
- A completed 2026 race can be selected and its data fetched into a snapshot: met.
- The leakage test passes: met.
- A rerun works offline from the cache: met.
- Invalid files are rejected with row-level errors: Stage 2b (the importer). Downloaded data is already checked with row-level reports.

**Open issues:**
- 2b and 2c remain. That includes `scheduled_laps` and `lap_length_m`, which are missing until the FIA circuit maps are read.
- Four snapshots now exist under `data/processed` (9.4 MB each). They are immutable; old ones can be deleted by hand.
- Nothing committed.

**Next step:** on your "continue", Stage 2b: the file importer, with mapping files, unit conversion, row-level rejection and templates.

**Checkpoint outcome (2026-11-11):** the user said "continue". The commit question was again not answered, so nothing was committed.

### Stage 2b: file importer (at checkpoint)

**Start of work:** `uv run pytest -q`: 124 passed.

**Built** (D-030):
- `f1sim/data/datasets.py`: 8 dataset types with typed fields, SI units, ranges, choices and keys; it also generates the templates.
- `f1sim/data/importer.py`: mapping files, CSV, XLSX, JSON and Parquet reading, conversion, row-level validation, storage of accepted imports.
- `templates/`: header-only CSV and mapping per dataset, plus a README.
- `user_<dataset>` tables in snapshots, read through `DataView` like the rest.
- CLI: `f1sim data import <file> --mapping <m>` and `f1sim data imports`.
- `tests/test_importer.py`: 27 tests.

**Problems met and fixed:**
- `92347 ms × 0.001` gave `92.34700000000001 s`. Conversions now divide (`92347 / 1000 = 92.347`), keeping exact decimals exact.
- Two older tests used `data status` and `data import` as examples of unbuilt commands. Both commands now exist, so the tests use a command that is still planned.
- Problems are now listed in row order, and files with a byte-order mark (common from Windows tools) are read correctly.

**Evidence** (Windows 11, Python 3.15.2, PowerShell):

| Command | Result |
|---|---|
| `uv run pytest -q` | **151 passed**, exit code 0 |
| `uv run f1sim data import bad_sets.csv --mapping sets.mapping.yaml --data-dir <scratch>` | **Exit code 3, nothing imported.** Four problems listed: row 3 `New` 'maybe' (not true or false); row 3 `Laps` '-1' (out of range 0 to 100); row 3 duplicate key, same as row 2; row 4 `Compound` 'X' (not a known compound). The full report was written to `imports\rejected\…errors.csv` |
| Same with `good_sets.csv` | Exit code 0, stored as `20261111T140528Z-tyre_sets-59ce139b` |
| `uv run f1sim data imports --data-dir <scratch>` | Lists that import |

The demonstration used a scratch data folder, so no invented rows reached the real `data/imports`, or from there the real snapshots.

**Tests cover:**
- each defect on its own row and column: wrong type, out of range, `0` checked rather than treated as missing, unknown choice, non-whole number, missing required value, unknown session code, malformed event id, unreadable time;
- duplicate keys naming both rows;
- missing time zones;
- missing columns and empty files;
- eight kinds of bad mapping;
- unknown events and drivers;
- XLSX, JSON and Parquet;
- unit conversion (%, °F, ms, km/h);
- templates matching their definitions;
- CLI rejection and storage, and refusal of a second import of the same file;
- an import reaching the snapshot and staying invisible before its declared `available_from` (`LeakageError`).

**Done criterion (brief 17, Stage 2):** invalid files are rejected with row-level errors: met.

**Open issues:** Stage 2c remains. Nothing committed.

**Next step:** on your "continue", Stage 2c:
- download the FIA event documents (Final Starting Grid, penalties, circuit maps) into `reference/`;
- the computed grid, with the São Paulo 22/22 acceptance test, and reconciliation with the official grid;
- compound nominations;
- comparing all 2026 regulation issues to fill in effective dates.

Reading PDFs needs a PDF text library: a new dependency, which I will propose first.

**Your answers at this checkpoint (2026-11-11):**
- PDF library: **pypdf** (P-010, approved).
- **Commit now.** Everything from Stages 1 to 2b was committed on `master` as `c5ad6cd`. `data/` stays git-ignored, so no downloaded or imported data is in git.

Then you said "continue".

### Stage 2c: FIA documents, starting grids and circuit lengths (at checkpoint)

What remains of Stage 2 is now 2d: compound nominations and the comparison of the regulation issues (D-031).

**Start of work:** `uv run pytest -q`: 151 passed (in 78 s; the laptop was slow).

**Built** (D-031 to D-033):
- `pypdf==7.0.1` added (P-010).
- `f1sim/data/sources/fia.py`: event-name matching, document pages, Final Starting Grid and circuit-map parsing, Paris-time publication stamps.
- FIA added as a third source in the freeze (`--source fia`, 10.5 s spacing).
- `f1sim/data/grid.py`: the computed grid, GRID-01 to GRID-05 and GRID-07.
- New regulation GRID-04 (15 places, B2.5.4(b)(iv)).
- New tables `grids`, `penalties` and `circuits`. `events.lap_length_m` and `events.scheduled_laps` are now filled.
- PDF-text cache.
- `f1sim event show` prints the lap length, scheduled laps and grids.
- `tests/test_fia_and_grids.py`: 7 tests.

**Checks before downloading:**
- fia.com's `robots.txt` allows the document pages and files and asks for a 10 s crawl delay.
- The documents index and one event page were read to learn the structure.
- The Miami timestamps show the FIA's "CET" means Paris local time (D-031).

**Problems met and fixed:**
- **CLI.** The freeze command did not accept `--source fia`. The first background run stopped at argument parsing with exit code 2.
- **Page templates.** São Paulo's documents page uses a different layout, and the parser *silently* found none (exit code 9, "no 2026 FIA documents"). Now both layouts are read, and an unreadable 2026 link raises an error (D-033).
- **Car numbers.** A computed grid row had no car number for drivers who qualified but did not start. Those drivers are now left out of the computed grid and logged (D-033).
- **PDF layout.** The Baku and Singapore-sprint grid PDFs extract one field per line; both layouts are read now.
- **My bug.** A loop variable reused the document's name (`d`); renamed.
- **Speed.** A snapshot build took 37 s, mostly PDF text extraction; with the text cache, a rebuild takes 9 s.

**Evidence** (Windows 11, Python 3.15.2, PowerShell):

| Command | Result |
|---|---|
| `uv run f1sim data freeze --source fia` (resumed after the fix) | Complete: 47 PDFs and 21 pages over 20 events, 0 failed, 0 throttled. Content hash `a6b795d5…0018aa` |
| Network blocked: `.venv\Scripts\f1sim.exe data freeze --offline --source fia` | Exit code 0, 0 requests sent, complete, **same content hash** |
| `uv run f1sim data snapshot` | Builds with `grids`, `penalties` and `circuits`. 37 s the first time, 9 s with the PDF-text cache |
| Snapshot check | **The computed race grid equals the FIA Final Starting Grid at all 20 races**, every position. All 6 sprint grids read. Lap lengths read for all 20 circuits. Sector lengths missing only for Austria: its map's text holds one of the three, and that is logged |
| Scheduled laps (RACE-01/02) against the winner's laps, non-holdout races | Two differ, as races cut short would: Canada 70 against 68, Sepang 56 against 55. Logged, not changed |
| `uv run pytest -q` | **158 passed** in 46.7 s, including the São Paulo 22/22 acceptance test on the real FIA documents |

**Holdout (P-005):** rounds 10, 14 and 18 were processed. For them, only grid agreement was looked at, since the grid is published before the race. Their scheduled-lap check, which could reveal a shortened race, was not looked at.

**Done criteria (brief 17, Stage 2):** all four are now met:
- a completed race selected and fetched into a snapshot (2a);
- invalid files rejected with row-level errors (2b);
- the leakage test (2a);
- an offline rerun (1b, 2a, 2c).

The STAGE_PLAN acceptance test (São Paulo 22/22) passes. 2d remains: compound nominations, and dating every regulation issue.

**Open issues:**
- Penalties come from the Final Starting Grid's own notes, so the computed grid exists only when the official one does. Reading the stewards' individual decisions would make it available earlier.
- No computed sprint grids yet: they need the Sprint Qualifying classification.
- Overtake detection and activation points, and Straight Mode zones, are on the circuit maps but not parsed yet (Stage 4).
- The new code is not committed (the last commit is `c5ad6cd`).

**Next step:** on your "continue", Stage 2d:
- compound nominations for each 2026 event, from Pirelli's announcements, into a checked table with status `from secondary source`;
- downloading every 2026 issue of Sections A, B and C, and comparing the articles the simulator uses, to fill in effective dates and resolve the seven values to check by eye where the text allows.

**Checkpoint outcome (2026-11-11):** you asked what had been built and how to run a simulation (both answered), then said "continue". The 2c commit question was not answered, so nothing was committed.

### Stage 2d: regulation issues checked; compound nominations (at checkpoint; completes Stage 2)

**Start of work:** `uv run pytest -q`: 158 passed.

**Built** (D-034, D-035):
- The FIA freeze also takes the 13 regulation issues in force during the 2026 races (A 02–03, B 05–09, C 16–21), from fia.com's regulations archive, and the FIA "Pirelli Preview" of every event.
- `f1sim/config/regulation_check.py` and `f1sim data check-regulations`.
- Regulation files updated: established effective dates, with notes naming the issues checked; new rule EN-08.
- The table `compound_nominations`, and `stints.compound`.
- `fia.cached_pdf_text`, shared by the normaliser and the checker.
- `tests/test_regulation_check.py`: 13 tests. Two nomination tests in `tests/test_fia_and_grids.py`.
- The regression reference was regenerated, because the regulation parameters changed (D-032 covers the reason: the parameter hash changed, the result hash did not).

**Problems met and fixed:**
- **Table of contents.** The first check found nothing in Sections A and B. The cut at "approved changes for subsequent years" hit the table of contents at the front, not the appendix at the back. Now it cuts at the last occurrence.
- **Units.** Comparisons now convert the files' SI values back to the published units (305,000 m is 305 km).
- **My parser.** The points-table parser swallowed the next row's ordinal ("2nd"); it now tokenises the rows.
- **Ligatures.** PDF ligatures ("di‘erent speciﬁcations") hid TYR-05 in three issues; the text is normalised now.
- **Wrong appendix.** A naive search would have taken the 2027 race distance (290 km) from Issue 09's appendix; that appendix is now excluded.
- **Nominations source.** The web search for nominations returned mixed results, including races not on the 2026 calendar, so they were not used as data. The nominations come from the FIA's Pirelli Preview documents instead, and the web sources serve only as cross-checks.

**Evidence** (Windows 11, Python 3.15.2, PowerShell):

| Command | Result |
|---|---|
| `uv run f1sim data freeze --source fia` | 13 regulation issues and 24 Pirelli Previews added; 0 failed |
| `uv run f1sim data check-regulations` | **81 checks: 72 match, 3 tracked changes (EN-07 in C17; EN-08 in C20 and C21), 0 mismatches**, 6 report-only. Exit code 0 |
| Snapshot | `compound_nominations` for all 20 completed events. São Paulo race stints: SOFT is C5 |
| Network blocked: `.venv\Scripts\f1sim.exe data freeze --offline --source fia` | Exit code 0, 0 requests sent, complete, content hash `ca3cdf71…` |
| `uv run pytest -q` | **173 passed** in 60 s |

**Nominations read (hard/medium/soft):**
- C1/C2/C3: Suzuka, Silverstone.
- C2/C3/C4: Shanghai, Barcelona, Spa, Zandvoort, Madrid, Sepang, Austin.
- C3/C4/C5: the other 11.
- 11 events agree with an independent second source; none disagrees.

**Check-by-eye items** (REGULATIONS.md 7): 3, 4, 5 and 7 resolved. Item 1 is narrowed to a tracked change, kept `unverified`. Item 2 is partly open. Item 6 was not checked (not used).

**Stage 2 is complete.** All done criteria met; acceptance test passed.

**Open issues:**
- The mandatory race tyre specifications (TYR-07) are not in any document read so far.
- The −250 kW floor in Issues 16–17 (Stage 4).
- Rounds 21 to 23: rerun `uv run f1sim data freeze` after each race.
- Nothing committed since `c5ad6cd`.

**Next step:** on your "continue", Stage 3, the validation harness:
- the backtest runner, using the Stage 1 engine and Stage 2 data, with `as_of` at each race start;
- metrics with bootstrap intervals over races;
- the baselines (grid order, qualifying pace, long-run pace, simulator without incidents);
- the holdout enforced (P-005);
- `MODEL_PERFORMANCE.md` v0.

The Stage 1 engine has no estimation layer yet, so the first backtest needs a minimal estimation step: base pace from qualifying and practice, plus fixed defaults. Each default will be labelled `assumed`.

## Session 3 · 2026-11-12 · Stage 3 start, blocked by Windows Smart App Control

**Start-of-session test run:** `uv run pytest -q` → **collection errors, 0 tests run.** Every test module that imports pandas fails with `ImportError: DLL load failed while importing _cyutility: An Application Control policy has blocked this file.`

**What happened (risk R-23):**
- Windows Smart App Control is in enforce mode on this PC (`VerifiedAndReputablePolicyState` = 1).
- It blocks unsigned compiled files unless Microsoft's cloud service rates them as reputable.
- The blocked files have not changed since they were installed on 2026-11-10. The same files passed on 10 and 11 November (173 tests). The Code Integrity log has no block events for those days.
- Verdicts are not stable from hour to hour:
  - `pandas\_libs\_cyutility.cp315` is blocked on every attempt (55 events).
  - `scipy\integrate\_vode` was blocked at 15:32, then loaded on three retries.
  - Two other scipy files were each blocked once.
  - numpy, pyarrow, matplotlib, PyYAML and pypdf load.
- The interpreters themselves are signed and start. The uv launcher `~\.local\bin\python3.14.exe` is blocked; the project does not use it.

**Python 3.14 tried (your choice), in a scratch environment outside the project:**
- Same pinned versions.
- pandas loads after one block on `tzconversion`.
- But pyarrow's `_fs` and `_acero` are blocked on every attempt, so Parquet snapshots cannot be read.
- Not adopted. The project stays on 3.15, and D-018 is unchanged.
- No project file, setting or dependency was changed.

**Not done, on purpose:** no change to Windows security settings, and no attempt to get round the block (signing, renaming or moving files, or trying package versions until one passes).

**Outcome:**
- **You switched Smart App Control off.** The registry reads `VerifiedAndReputablePolicyState` = 0.
- **You asked for extra care before anything is downloaded or accessed.** The rules are recorded as D-036.
- **Test rerun.** `uv run --locked pytest -q` gives **173 passed in 110.5 s**, on the unchanged environment, with nothing reinstalled. The run took 60 s on 2026-11-11; the extra time is probably Defender scanning files on first use, and it will be watched.

### Stage 3: validation harness, model v0 and baselines (at checkpoint)

**Built:**
- **Holdout exclusion in `DataView`** (`exclude_events`, D-037). The holdout is invisible to every prediction input as well as to scoring.
- **Pre-race facts** (`estimation/prerace.py`): starters from the official grid, with pit-lane starters behind it; best qualifying laps; practice long-run pace.
- **Model v0** (`estimation/v0.py`, `config/model_v0.yaml`, D-038): qualifying pace, the official grid, team stationary times from earlier races, your overtaking priors, and neutral assumed values for the rest. It has no incidents, so it is also the "simulator with incidents switched off" baseline.
- **Metrics** (`validation/metrics.py`, D-039): position error, Spearman and Kendall over classified finishers; Brier score for win, podium, points and not classified; log loss for win, podium and points; RPS. Every metric has a race-level bootstrap interval and paired differences.
- **Baselines** (`validation/baselines.py`, D-040): grid order, qualifying pace and practice long-run pace. Each is turned into probabilities by a rank-noise model fitted walk-forward.
- **Backtest runner** (`validation/backtest.py`). Each race is predicted from its race-start view only and scored through a separate view. Records are stored under `data/backtests/` (D-041).
- **Command:** `f1sim validate backtest`.
- **Snapshot rebuilt** offline from the raw cache: `2026@20261112T160030Z-6be25813`. It adds the compound nominations missing from the 2026-11-11 snapshot.

**Test evidence:** `uv run --locked pytest -q` gives **191 passed in 114.2 s** (18 new, in `tests/test_validation.py`). On the real data:
- a traced backtest of 3 races reads no row dated after its race start, and no holdout row;
- after every row published after Hungary's start is scrambled, Hungary's forecasts and parameter hash are unchanged, while its scoring changes;
- holdout and incomplete races are refused;
- results are identical with 1 or 2 workers.

**Backtest** `20261112T162052Z-backtest-763eb922` (seed 20261112, 1,000 simulations per race):
- 17 races in 45 s with 4 workers. A rerun without storing reproduces the table exactly.
- Results are in `MODEL_PERFORMANCE.md`. In short:
  - v0 orders the finishers as well as the qualifying-pace order (position error 2.36 against 2.34), and better than the grid order (2.57; paired difference 0.21 [0.07, 0.39]).
  - On points, not-classified and RPS, v0 is clearly worse than the calibrated baselines. It has no retirements and an uncalibrated pace uncertainty, and its points log loss is 1.19 against 0.52.
  - Practice long-run pace is a poor predictor: Spearman 0.20.

**Maths notes:**
- **Metrics.** The rank metrics use each finisher's predicted rank among the actual finishers, so they do not depend on retirement modelling. Each race weighs the same.
- **Order noise.** Each baseline's sigma is fitted by minimising the finishing-order RPS on earlier races, then shrunk toward 3 positions with a weight of two races. Its retirement rate has a Beta prior of mean 0.12, worth one race.
- **Seeds.** Each race's seed is derived from the master seed and the round.

**Limitations:**
- v0 is deliberately minimal: no tyres, every car on one stop, no incidents, every race treated as dry.
- 17 races, so the intervals are wide.
- The first three races ran under the earlier energy rules.
- Three races had wet running (U-11).
- The lap-time, tyre and strategy metrics need the Stage 4 models.
- No bookmaker baseline, because none was supplied.

**Open:** nothing committed since `c5ad6cd`. Stages 2c, 2d and 3 are uncommitted, so the backtest record shows "uncommitted changes".

**Next step:** on your "continue", Stage 4, performance modelling, in the order given in `STAGE_PLAN.md` 3: lap filters, tyre model, pace model and so on. Every addition is backtested against this v0 row and kept only if held-out error falls. On the evidence above, the cheapest gains are a calibrated pace uncertainty (Stage 4) and a retirement model (Stage 5, race dynamics).

**Checkpoint outcome:** you said "yes commit, then continue". Committed as `95cb318` ("Stages 2c to 3: FIA documents, regulation check, validation harness"); the working tree was clean; nothing was pushed.

### Stage 4a: race-pace model v1 (at checkpoint)

**Split** (D-042): 4a race pace from timing data; 4b telemetry segment model; 4c energy, active aero and the profile tables.

**Telemetry download** (D-042). You approved it under D-036.
- The plan had 748 requests. One file was measured first: 3.5 MB served, 0.17 MB stored.
- The rest ran in the background: 748 of 748 entries, no failures, 3.56 GB served and 174 MB stored, 1,707 s.

**Built:**
- **Representative-lap filters** (`estimation/laps.py`, D-043). The 17 scored races keep 14,807 of 20,467 laps, and each filter's count is reported.
- **Per-race fits** with leave-one-stint-out curve comparison (`estimation/racepace.py`).
- **Race history** cached per backtest (`estimation/history.py`).
- **Model v1** (`estimation/v1.py`, `config/model_v1.yaml`, D-044):
  - qualifying gaps with empirical-Bayes qualifying-to-race corrections;
  - pace uncertainty calibrated by nested walk-forward;
  - tyre offsets and curves pooled by role;
  - the trend sets the fuel effect;
  - one common clean-air plan.
- **Engine degradation table** (`TyreConfig.deg_table_s`). The demo hash is unchanged.
- **Component metrics** (`validation/components.py`, D-046).
- **Multi-model backtests** (`--models`).
- **Telemetry freeze** (`f1sim data telemetry`).

**Found and fixed while building v1.** Each was found by inspecting pre-race estimates or by a test, not by tuning on results.
1. **Tyres pooled by C-number were confounded with circuit severity.** Softer compounds appeared to degrade less, and the medium appeared slower than the hard. Changed to pooling by role before any v1 result.
2. **A 121.7 s sprint-qualifying "best" lap** (Miami) and a 25% Cadillac sprint effect. Added the 107% rule and a minimum of 8 laps per driver.
3. **A compound used by one team in a sprint was confounded with that team's pace.** Least squares gave +19 s and +21 s. Added a ridge penalty on compound offsets. The first weight (50 laps) biased identified offsets in the recovery test, so it was lowered to 5 laps.

**Runs, all reported** (seed 20261112, 1,000 simulations per race, 17 races):
- `…171521Z-backtest-f2d14835`: first v1 run, before fixes 2 and 3. RPS 0.148 against v0's 0.158. **Superseded.**
- `…171908Z-backtest-ae88d8a0`: v1b against v1, before fixes 2 and 3. **Superseded.**
- `…172150Z-backtest-e21a5f34`: v1c, before fixes 2 and 3. It revealed defect 2 (Miami lap error 3.00 s). **Superseded.**
- `…172600Z-backtest-17364f37`: v0, v1b, v1 and v1c with fixes 2 and 3, but compound ridge 50. **Superseded** by the final run below.
- **`20261112T173419Z-backtest-ddd670c8`: final code. This is the record** (MODEL_PERFORMANCE.md, Model v1). It ran in the background, with 7.6 to 11.6 s of simulation per race for the four models.
  - **v1 kept:** against v0, RPS +0.011 [0.007, 0.014] and position error +0.05 [0.01, 0.09].
  - **v1b and v1c rejected** under D-045.
  - **v1 still trails qualifying pace** on RPS by 0.016 [0.003, 0.028], mainly on points and not classified (no retirements yet).
  - **Components:** debiased lap error is 0.81 s for both v0 and v1; degradation-slope error is 0.031 against 0.045 s per lap, with an interval touching zero.
  - **Lap bias** varies by circuit by several seconds (Catalunya −4.4 s). Race-to-qualifying pace differs by circuit; possibly energy management (4c).

**Test evidence:** `uv run --locked pytest -q` gives **204 passed in 157 s**, none skipped or failed. The new tests are the 12 in `tests/test_stage4.py` and 1 in `tests/test_validation.py`. The traced and scrambled-later-data walk-forward proofs now also run model v1.

**Limitations:**
- **No retirements, Safety Cars or weather** (Stage 5).
- **One common plan for every car** (rival policies are Stage 5).
- **Fixed assumed pit-lane loss.**
- **Per-race fits are least squares,** with shrinkage only across races; the mixed model of MATHS.md 1.4 is not built.
- **Tyre ages:** starting ages of used sets read 0 in most stints (U-08).
- **Yellow-flag filter by time** removes more laps than needed.
- **Many modelling choices were made with all 17 races in view.** The rule and the declared variants limit this, and the holdout (Stage 8) is the real test.

**Next step:** on your "continue", Stage 4b, using the frozen telemetry:
- circuit segmentation from qualifying traces;
- car profiles by segment type;
- the clipping index;
- the segment-level Ferrari gain and loss explanation for one event.

**Checkpoint outcome:** you said "yes, continue". Committed as `6cfe440` ("Stage 4a: race-pace model v1, component metrics, telemetry freeze"); the tree was clean; nothing was pushed.

## Session 3, continued · 2026-11-13 · Stage 4b

### Stage 4b: telemetry, circuit segments, segment profiles, clipping index (at checkpoint)

**Built** (D-047):
- **`DataView.telemetry`:** frozen car data through the as-of read path, with the same availability as the session's laps.
- **Lap traces** (`estimation/traces.py`): integrated distance scaled to the lap, alignment by speed trace, and filters for stale, gappy and badly scaled laps.
- **Segmentation** (`estimation/segments.py`), into straights, braking zones, corners and traction zones, cut at sector ends, as versioned and editable circuit files.
- **Team profiles** by segment type and by sector, and the clipping index (`estimation/profiles.py`).
- **A segment-level explanation with bootstrap intervals** (`estimation/explain.py`).
- **Commands:** `f1sim segments build` and `f1sim segments explain`.
- **Circuit files** for all 17 scored circuits, in `config/circuits/2026/`.

**Telemetry problems found, and what was done:**
1. **Stale feed.** OpenF1's car data for the Hungary race holds stale values for every driver from about lap 7: 80% of samples repeated. Before this was understood, it looked like lap-start drift of minutes. Hungary's race telemetry is excluded (97 of 1,229 laps pass), and a test pins this.
2. **Dropped samples.** Gaps up to about 1.5 s are normal, so the gap limit was raised from 1 s to 2 s.
3. **Wide alignment searches lock onto neighbouring laps:** Suzuka had a 22.5 s outlier. The search is now ±25 s for the first lap and ±5 s after that.
4. **No sector lengths in the Red Bull Ring circuit map.** Sector ends now come from timed sectors.

**Segmentation problems found and fixed.** Three labelling rules failed before the final one:
- corners as "partial throttle, speed falling" (4 corners at Hungary);
- a speed band without the own-valley rule (one 515 m corner through the Mexico esses);
- merging short pieces into the longer neighbour, which chained corners together.

**Clipping-index bias found and fixed.** Reading the end speed 5 m before a straight ends mixed in braking, because samples are about 20 m apart at that speed. That added 1 to 2% of artificial clipping, which a test caught. With the fix, Mexico City race clipping on the main straight has a field median of 0.3%: Ferrari 0.4%, Mercedes and Red Bull 0.2%, McLaren 1.7%. The first version showed 6 to 9%. In qualifying the field median is 2.3%: Ferrari 1.9%, Red Bull 4.0%. **The first version's clipping numbers were mostly the artifact,** and none of them were used.

**Usable laps** (qualifying fast laps; race representative laps):
- 12 of 17 races keep 95 to 100% of race laps.
- Shanghai 73%, Suzuka 80%, Monza 85%, Hungary 8%.
- Qualifying 45 to 60 laps per event.

**Ferrari explanation** (`docs/reports/2026-19-rodriguez-ferrari-segments.md`). Mexico City was chosen by data quality: the most recent dry non-holdout race with clean telemetry in both sessions.
- **Qualifying.** Ferrari's summed segment times were fastest, but its lead over Red Bull is not clear: −0.085 s [−0.255, +0.103].
  - Ferrari gained clearly in corners, by −0.350 s [−0.513, −0.190], and in traction, by −0.079 s.
  - It lost clearly on the straights, by +0.272 s [+0.190, +0.355]. Its top speed on the second straight was 322 km/h against Red Bull's 336.
- **Race** (representative laps). Ferrari was fastest on summed segment times, −0.298 s per lap against Mercedes. The gain came from traction (−0.146 s [−0.174, −0.119]), corners and braking. Race laps differ in fuel, tyres and traffic, so this is pace on the laps that pass the filters, not a like-for-like car comparison.

**Test evidence:** `uv run --locked pytest -q` gives **216 passed in 213 s**, none skipped or failed. There are 12 new tests in `tests/test_segments.py`, and one Stage 3 test was made independent of the date.

**Limitations:**
- Segment-type profiles are per event. They are not pooled across events, and not yet used by the race model, so the backtest is unchanged from 4a.
- No overtaking or Straight Mode zones.
- No intervals for single segments or speeds.
- Car and driver are not separable.
- 4 Hz data.

**Next step:** on your "continue", Stage 4c:
- the energy and active-aero model: state of charge, energy modes and Overtake, as a configurable, openly assumed model calibrated against the clipping index where possible;
- the driver and Ferrari profile tables;
- a backtest of any model change against v1, under D-045.

**Checkpoint outcome:** you said "continue", then answered three questions:
- **Storage:** experiment schema 2, yes.
- **Defaults:** energy effects inert until calibrated.
- **Commit 4b:** commit now, as `ebfbeab` ("Stage 4b: telemetry traces, circuit segments, profiles, clipping index"). The tree was clean; nothing was pushed.

### Stage 4c: energy model, driver traits, Ferrari profile (at checkpoint; completes Stage 4)

**Built** (D-048, D-049):
- **The energy model in the engine:**
  - state of charge per car per lap inside the 4 MJ window;
  - save, neutral and attack modes per stint, with assumed magnitudes;
  - Recharge never above the limit;
  - Overtake within the 1 s detection gap, with its 0.5 MJ allowance and a pass bonus.

  It is inert by default, as you chose: all cars neutral, pass bonus 0.
- **Integrity check 8** extended to state of charge and Recharge.
- **Experiment schema 2,** with `soc_mj`, `energy_mode` and `overtake` in laps and `energy` in attribution. Schema 1 still reads, with those columns missing. `MODEL_VERSION` is `stage4c-energy`.
- **Clipping time loss** (seconds per lap) alongside the clipping index.
- **Driver traits** and the **team profile:** `f1sim profiles drivers` and `f1sim profiles team <team>`. The reports are `docs/reports/2026-driver-profiles.md` and `docs/reports/2026-ferrari-profile.md`.

**Proof that the energy model changes nothing by default:**
- the demo's per-car mean positions over the regression run are identical; only the hash changed, so the reference was regenerated with the reason logged;
- `uv run f1sim validate backtest -n 1000 --seed 20261112 --models v0,v1` on the new engine reproduces the v0, v1 and baseline rows of MODEL_PERFORMANCE.md exactly;
- `test_neutral_energy_changes_nothing` compares lap times and events directly.

**Found and fixed:**
1. **Wear multiplier.** The driver's own effect absorbed part of their wear slope: a planted 0.7 read 0.91 in the recovery test. It is now measured within each stint.
2. **Rounding.** The Red Bull Ring circuit file failed validation on load: timed-sector ends were stored at full precision, segment boundaries at 0.1 m. Both are now at 0.1 m, and a test loads every circuit file.
3. **The Hungary race entered the Ferrari race profile** with 97 of 1,229 laps usable. A session now needs half its offered laps usable.
4. **Identical clipping costs.** The near-identical qualifying and race clipping costs were checked against a new per-event table in the report and found genuine.

**Ferrari profile, 2026,** over 17 events (16 race sessions), against the field median of teams, with intervals over events:
- **Lap:** faster by 1.23% in qualifying [1.09, 1.36] and 1.39% in the race [1.10, 1.69].
- **Where:** the gain is in traction (−3.0% in qualifying), corners (−2.4%) and braking (−1.7%). On straights it is −0.3% in qualifying [−0.49, −0.16] and −0.7% in the race.
- **Top speed:** 1.2 km/h below the field in qualifying [−2.8, −0.0]; the race interval includes 0.
- **Clipping:** slightly more than the field, +1.03 points in qualifying [+0.35, +1.70] and +0.69 in the race. Its time cost is about +0.01 s per lap, with an interval including 0.
- **Tyres:** wear multiplier 1.05 (raw 1.10) over 1,521 laps, so slightly faster wear than the field.
- **Qualifying-to-race conversion:** +0.03% [−0.15, +0.20], no clear difference.
- **Pit stops:** median stationary time 2.60 s (49 stops) against the field's 2.90 s.
- **Reliability:** 3 retirements in 34 starts, against 72 in 366 for the field.
- **Drivers:** Leclerc out-qualifies Hamilton by 0.14 s on a 90 s lap. Race pace within the team is equal (±0.02 s). Hamilton's tyre multiplier is 1.08, Leclerc's 1.01. Leclerc gains +1.37 places on lap 1 against the grid-slot average, Hamilton +0.82.

**Test evidence:** `uv run --locked pytest -q` gives **228 passed in 346 s**, none skipped or failed: 7 energy tests, 4 profile tests and the circuit-file test are new. The suite now takes nearly 6 minutes, most of it real-data telemetry and backtest tests. A quick subset (`-m "not integration"`) is worth adding in Stage 5.

**Limitations:**
- Every energy magnitude is assumed, and inert until Stage 5 and 6.
- Segment-type profiles are not yet used by the race model.
- Car and driver are not separable.
- Retirement causes are not in the data.
- No wet-weather trait.

**Next step:** on your "continue", Stage 5, race dynamics and uncertainty:
- traffic and overtaking, calibrated on 2026 passes, including Overtake at the detection gap (U-09);
- pit stops and double-stacking;
- strategy policies for every car;
- Safety Car, VSC and red flags;
- incidents and reliability (retirements, which v0 and v1 lack);
- weather and scenario profiles.

Each change will be backtested against v1 under D-045.

## Session 4 · 2026-11-15 · Stage 5a

You said "commit, and continue". Stage 4c was committed as `99f577e`. You then approved experiment schema 3 and the 2023–2025 OpenF1 download ("yes to both").

### Stage 5a: non-starts, retirements, Safety Car, VSC, red flag; model v2 (at checkpoint)

**Built** (D-050, D-051):
- **History download.** `f1sim data history` fetched OpenF1 `race_control` and `pit` for the 70 Grand Prix races of 2023–2025, with each season's calendar, at the usual polite rate. Raw files are local and git-ignored.
- **The engine:**
  - non-starts, and retirements on lap 1 and later laps;
  - neutralisations triggered by retirements, plus independent ones;
  - Safety Car laps (queue and catch-up), VSC laps (common pace) and red-flag laps (lead-lap restart spacing);
  - cheaper stops under neutralisation;
  - Overtake off under a Safety Car and on the lap after;
  - a `neutralisation` attribution component and a per-lap track status.

  With incidents off it is exactly the 4c engine: 40 demo races match lap for lap.
- **Integrity:** checks 3, 4, 5, 7 and 9 allow stopped cars, and new check 11 forbids passing under a Safety Car or VSC.
- **Experiment schema 3** (`attribution.neutralisation`). `MODEL_VERSION` is `stage5a-incidents`, and the regression reference was regenerated with unchanged mean positions.
- **Model v2:** v1 plus incident parameters, walk-forward from the earlier 2026 races and a circuit factor from 2023–2025.
- **Variants v2b and v2c,** declared before any result.

**The exploration that set the priors** (all 17 non-holdout races; the priors are weak for this reason):
- 72 retirements in 366 starts, 2 on lap 1; non-starts 2.1%.
- 14 Safety Cars, 20 VSCs and 4 red flags. 11, 9 and 2 of them came within one lap of a retirement.
- Lap-time ratio 1.39 under a Safety Car and 1.33 under a VSC.
- History, 2023–2025: 0.66 Safety Cars, 0.46 VSCs and 0.16 red flags per race.

**Found and fixed:**
1. **A Safety Car interrupted by a red flag** (Mexico City, lap 44) was paired with a later Safety Car's end message, giving a 19-lap period and a lap ratio of 0.99. Periods now end at their own end message or at the next deployment of any kind. Separately, Sepang's lap-43 VSC has no ending message; the Safety Car on lap 45 replaced it, so it is now 2 laps.
2. **A lapped car could retire after the chequered flag.** In the first backtest attempt, 3 of 50 Shanghai races failed check 4. When this happens the engine now re-runs with the flag time known, as it already did for passes after the flag, and repeats until nothing changes.
3. **A red-flag restart un-lapped cars.** It re-spaced every car, including cars two laps down, so they skipped a lap. In the first full backtest, 46 of 1,000 Albert Park races in v2c failed checks 3, 4 and 7. Only lead-lap cars are re-spaced now. A test reproduces the exact failure.
4. **Two smaller fixes:**
   - laps after every car has stopped were left uninitialised, and are now missing;
   - a neutralisation event's time could come from a stopped car's frozen time.

**Backtest** `20261115T162916Z-backtest-bd64e91c`, from `uv run f1sim validate backtest -n 1000 --seed 20261112 --models v1,v2b,v2c,v2 --markdown`, over 17 races:
- **v2 is kept over v1:**
  - RPS 0.129 against 0.148, paired +0.019 [0.007, 0.031];
  - position error unchanged;
  - not-classified Brier 0.143 against 0.187.
- **v2 is now ahead of the qualifying-pace baseline on RPS,** by 0.003 [0.001, 0.004]. It is still behind on points log loss.
- **v2c is rejected:** RPS +0.004 [0.001, 0.007], so team hazards help.
- **v2b ties v2:** RPS +0.00007, 9 races to 8. The neutralisations are kept by the rule, but nothing measurable supports them yet (R-24).
- **The v1 and baseline rows reproduce exactly.**

**Test evidence:** `uv run --locked pytest -q` gives **245 passed in 191 s**, none skipped or failed. `tests/test_incidents.py` adds 17 tests, including the brief's "Safety cars compress the field".

**Limitations:**
- One hazard per team covers every cause; driver errors and collisions are not separate.
- Neutralisation magnitudes are assumed: catch-up 1.20, queue gap 1.0 s, restart gap 0.25 s, bypass 25 s.
- Lane loss is still one assumed 20 s.
- Cars do not react to a Safety Car, so its strategic effect is missing.
- No time limits, no red-flag tyre changes, and no unlapping.
- Madrid and Sepang have no circuit history.

**Next step:** on your "continue", Stage 5b:
- pit-lane loss per circuit from the 2023–2025 and 2026 pit data;
- stationary-time distributions and double stacks;
- overtaking calibrated on 2026 passes, including Overtake at the detection gap (U-09).

Each will be backtested against v2 under D-045.

## Session 4, continued · 2026-11-16 · Stage 5b

You said "yes": Stage 5a was committed as `a9b9e76`.

### Stage 5b: pit stops and overtaking calibration; model v3 (at checkpoint; not kept)

**Built** (D-052):
- **Engine:**
  - stationary time per stop, as a team median times a log-normal spread, plus a rare delay drawn from a list;
  - double-stack queueing, where a team's second car waits for the first plus a buffer.

  Both are off unless given; the demo's result hash is unchanged. `MODEL_VERSION` is `stage5b-pits`.
- **`map_simulations`:** a per-simulation function over several specs in one worker pool, for calibration.
- **Pass counting** (`estimation/overtaking.py`), the same for real and simulated races, and a walk-forward overtaking scale fitted by simulating each earlier race.
- **Pit estimates** (`estimation/pits.py`): green-flag stops after lap 3, team medians, spread, delays, and lane loss per circuit from the 2023–2025 lane times.
- **Model v3** and the declared variants v3b and v3c.

**The exploration that set the weak priors** (17 non-holdout races):
- **Stationary times:** body median 2.8 s, log sd 0.16, team medians 2.5–3.3 s. 24% of green-flag stops are over 4 s, up to 27 s; served penalties cannot be told apart.
- **Lane times:** the 2023–2025 values match 2026 within about 1 s at most circuits, and lap-based lane loss is about 3 s below the lane time.
- **Passes against the gap at the line:** 41% under 0.4 s, falling to about 2% beyond 0.9 s.
- **U-09 answered:** there is no jump at the 1 s detection gap, so Overtake's effect cannot be measured with line timing.
- **Your circuit priors** match 2026 pass rates loosely (Spearman 0.48). With them, the engine makes a third to two thirds of the real passes; Monaco matches.

**Backtest** `20261116T104856Z-backtest-2d0bf35d`, from `uv run f1sim validate backtest -n 1000 --seed 20261112 --models v2,v3b,v3c,v3 --markdown`:
- Every RPS difference is under 0.0001. v2 minus v3 is −0.00006, with v3 better in 8 races of 17.
- **v3 is not kept, and v2 stays the current model.** v3 is better on points log loss (+0.005 [0.002, 0.010]), but the rule is RPS.
- The run reproduced an earlier run of the same code exactly.

**Test evidence:** `uv run --locked pytest -q` gives **255 passed in 369 s**, none skipped or failed. `tests/test_pits.py` adds 10 tests.

**Limitations:**
- Every car still runs one fixed plan, which is why pit detail changes so little.
- The pass model has no gap term (R-25).
- Delays include served penalties.
- Unplanned stops (damage) are not modelled.
- The bypass offset is one number for every circuit.

**Next step:** on your "continue", Stage 5c:
- strategy policies: plans that differ between cars, and reacting to a Safety Car;
- weather;
- scenario profiles.

A gap-based pass model is a candidate for a later declared variant.

### Stage 5c: strategy policies and plans that differ between cars; model v4 (at checkpoint; not kept)

You said "yes, commit and continue": Stage 5b was committed as `4e13303`. **Stage 5 is now split into 5c and 5d** (weather and scenario profiles), D-053.

**Built** (D-053):
- **Engine policy layer.** Per lap: the planned stop, a cheap stop under a Safety Car, a VSC window, a late stop for softs, and a free red-flag tyre change. Later stops are re-planned after an early one. Hold-position team orders. A `TYRE_CHANGE` event.
- Check 7 is extended for policy-driven stops. Without a policy the engine is unchanged (same result hash). `MODEL_VERSION` is `stage5c-policies`.
- **Plan menus,** drawn per car per simulation on the RIVAL_POLICY stream, passed as parameters (no change to the stored format).
- **Model v4** and the declared variants v4b and v4c.

**The exploration** (17 non-holdout races):
- Finishers ran 2–15 compound sequences per race. The first green-flag stop spread by a standard deviation of 1–16 laps.
- Under a Safety Car a mean 54% of cars pitted within two laps; under a VSC, 14%.

**Found and changed before any result:** the first plan-menu design drew plans with P ∝ exp(−cost/T).
- On the mechanism check, the real plans sat 15–44 s from the model's best plan, further than the average legal plan, so T ran to its 2,000 s bound.
- It was replaced by the stop-lap-spread design, declared before the backtest. The finding itself is R-26: the model's tyre costs do not rank plans the way teams do.

**Mechanism check** (Mexico City, 200 simulations; nothing tuned to it):
- spread 0.053 of race distance, other stop count 0.32;
- simulated first stops spread by 9.3 laps;
- pitting under a Safety Car 53% (real 54%), under a VSC 10% (real 14%).

**Backtest** `20261116T122719Z-backtest-b3a8d631`, from `uv run f1sim validate backtest -n 1000 --seed 20261112 --models v2,v4b,v4c,v4 --markdown`:
- v2 minus v4 RPS is −0.00009 (v4 better in 6 of 17 races).
- **v4 is not kept, and v2 stays the current model.** v4 is better on points log loss (+0.005) but worse on win and podium.
- The base plan is a one-stop finishing on softs at all 17 races, while teams mostly ran MEDIUM to HARD.
- The run reproduced an earlier one (`20261116T122001Z-backtest-d5ed2fc2`) exactly.

**Test evidence:** `uv run --locked pytest -q` gives **268 passed in 210 s**, none skipped or failed. `tests/test_policy.py` adds 13 tests.

**Limitations:**
- One policy for every car.
- No undercut cover and no traffic-avoiding extension.
- No `swap_if_faster` team order.
- The plans are centred on a biased best plan (R-26).

**Next step:** on your "continue", Stage 5d, weather and scenario profiles. These can hardly be backtested, because the data hold no pre-race forecast.

Alternatively, first fix the tyre costs behind the plans (R-26) as a declared variant, because Stage 6's strategy optimisation depends on them.

### R-26: tyre costs from the plans teams chose; model v5 (at checkpoint)

You said "yes commit, then fix the tyre costs": Stage 5c was committed as `c2e350d`.

**The cause** (exploration of the 17 non-holdout races):
- **The pooled lap-time fit gives the soft the lowest wear.** By Interlagos: HARD 0.063, MEDIUM 0.051, SOFT 0.033 s per lap.
  - Soft laps come mostly from gentle circuits (Marina Bay, Mexico City, Baku), hard laps mostly from severe ones (Catalunya, Shanghai, Hungaroring).
  - Within a race, the soft and hard slopes are about equal (median ratio of soft to hard 1.0, ranging from 0.15 to 1.9).
- **The data on real plans were messy.**
  - OpenF1's stint boundaries are wrong at some races: at Albert Park, Hamilton's stint ends on lap 27 while he stopped on lap 18.
  - Red-flag suspensions appear as pit stops of about 1,800 s (Monza, Zandvoort).
  - The lap-based lane loss of one race is noisy: at Albert Park its middle half runs from −2 to 18 s.

**Built** (D-054):
- `estimation/tyre_choice.py`: reads real plans, enumerates the plan set as arrays, and fits a choice model with a severity mixture (exact gradients, order constraints).
- `estimation/v5.py` with variants v5b and v5c; `config/model_v5.yaml`.
- `validation/plans.py` and `f1sim validate plans`.
- The engine is unchanged.

**Changed during the mechanism check, before any result:** the stop premium, the order constraints, and v3's pooling of the lane-time offset (D-054).

**Mechanism check** (built at four races; Mexico City simulated):
- **Values by Mexico City:** offsets MEDIUM −0.20 s and SOFT −0.56 s; wear 0.038, 0.062 and 0.103 s per lap; stop premium 33.5 s. The plan is MEDIUM for 29 laps, then HARD.
- **v5c:** 1.23 stops per car, 34% with two or more.

**Backtest** `20261116T203518Z-backtest-1b217485` (reproducing `20261116T171319Z-backtest-1b217485`), from `uv run f1sim validate backtest -n 1000 --seed 20261112 --models v2,v5b,v5c,v5 --markdown`:
- **v5 passes:** v2 minus v5 RPS +0.000011 (11 races better, 5 worse); position error 0.007 better.
- **v5b passes too** (+0.000009). **v5c fails** (−0.000204).
- **v5 is kept under the declared tie-break,** being 0.000001 below v5b.
- **v5's lap times are worse:** debiased lap error 0.887 s against 0.809.

**Plan scores** (`uv run f1sim validate plans --markdown`): plan-choice −8.76, lap-time −10.08, uniform −9.80 per car; +1.32 [−0.03, +2.83] over 10 races.

**Test evidence:** `uv run --locked pytest -q` gives **278 passed in 554 s**, none skipped or failed. `tests/test_tyre_choice.py` adds 10 tests.

**Limitations:**
- **Lap times and plans disagree about wear (R-27).** The engine carries the plan-fitted values in v5 and the lap-time ones in v5b.
- **Two-stop races are under-predicted.** There is no circuit-specific wear before a race; pre-2026 tyre data may not be used (D-016).
- **Used soft sets are read as new** (U-08).
- **The fit and its priors were designed on the same 17 races they are scored on.**

**Checkpoint outcome:** you said "commit, then v5b".
- Committed as `f661488`.
- **v5b is the current model.** The declared tie-break would have kept v5, by an RPS margin of 0.000001. v5b forecasts the same and keeps v2's lap-time accuracy.
- The records were updated to match: D-054, MODEL_PERFORMANCE, STAGE_PLAN and the v5 module docstring.

**Next step:** Stage 5d, weather and scenario profiles.

### Stage 5d: weather, the pre-start notices, scenario profiles; model v6 (at checkpoint; not kept)

You said "yes commit, then continue": the v5b record update was committed as `b0bb77f`.

**The exploration** (17 non-holdout races):
- **Notices before the start.**
  - The FIA rain risk is posted at 16 races: 0% at 8, 5–50% at 6, 90% at Sepang, 80% at Interlagos.
  - Low Grip Conditions were declared before the start at Sepang and Interlagos, and at Zandvoort, where they were withdrawn before the start.
- **What happened.**
  - **Interlagos** started wet: everyone was on intermediates, about 17–19% off the dry pace. The field switched to slicks across laps 10–17; slicks fell from +18% to +2% over 15 laps. Rain came back from lap 60.
  - **Sepang** was damp: 9 cars started on intermediates.
  - **Canada:** 7 started on intermediates, with no notice.
  - OpenF1's rain flag barely registers any of it.
- **Tyre-changing rain during a race:** 1 race in 17 (Interlagos), against risks summing to about 3.3.

**Built** (D-055):
- **The engine's weather,** off unless given: rain chain, wetness, tyre families, crossovers by car margin, Low Grip, wet hazard, and a free change at a red flag.
- **The tyre-rule fix** for wet-tyre users (B6.3.6).
- **The engine label** is `MODEL_VERSION` `stage5d-weather`; the regression hash is unchanged.
- **Code:** `estimation/weather.py`, model v6 with variants v6b and v6c, and scenario profiles with `--scenario`.

**Mechanism check** (Sepang, Interlagos, Miami; 200 simulations each):
- **Rain at face value:** at Sepang (90%), 182 of 200 simulations had rain.
- **Low Grip starts:** about a quarter of simulations put the field on intermediates.
- **No integrity failures** in 600 races.

**Backtest** `20261117T130440Z-backtest-94ec9b51` (reproducing `20261117T125704Z-backtest-94ec9b51`), from `uv run f1sim validate backtest -n 1000 --seed 20261112 --models v5b,v6b,v6c,v6 --markdown`:
- **v6 minus v5b RPS** is +0.000167 (v6 better in 2 races, worse in 6). **v6b:** +0.000040. **v6c:** +0.000293.
- **None is kept; v5b stays the current model.**
- **By race:** Interlagos is better under all three; Sepang is worse (a damp start taken for a wet one).

**Test evidence:** `uv run --locked pytest -q` gives **297 passed in 223 s**, none skipped or failed. 19 tests are new: `tests/test_weather.py` (8), `tests/test_scenarios.py` (10) and one CLI test.

**Limitations:**
- **The weather values are assumed;** only the rain scale is fitted.
- **The start condition** cannot tell damp from wet.
- **No weather-dependent pass rate or Safety Car rate,** beyond the retirement hazard.
- **Wetness is not stored in experiments.**
- **Scenarios only apply on the command line to the demo,** which has no incident or weather parameters. They apply to real-event models from Stage 6 on, when real events can be simulated from the command line.

**Next step:** on your "continue", Stage 6, strategy: manual strategies, the optimiser with staged evaluation, common-random-number comparisons, objectives and the Pareto front. The engine-versus-plan tyre-cost question (R-27) comes first in it.

### Stage 6a: manual strategies and their comparison on common random numbers (at checkpoint)

You said "commit and continue": Stage 5d was committed as `e9df827`. **Stage 6 is split into 6a and 6b** (D-056).

**Built** (D-056):
- **`estimation.models.ModelBuilder`:** the backtest's model dispatch, now shared. Any model for a completed, non-holdout race, from its race-start view. Three races rerun at seed 20261112 gave the stored per-race results.
- **Manual strategy files** (YAML) with validation, and `f1sim strategy create/show/validate`. Examples are in `templates/strategies/`.
- **Per-car policies in the engine** (`RaceConfig.car_policies`). With none, the engine is unchanged (regression hash unchanged).
- **The strategy's parameters:** `policy.car.<car_id>.*`, `strategy.energy_modes.<car_id>` and `strategy.fixed.<car_id>`, passed as parameters (no stored-format change).
- **`f1sim compare`:** objectives per car and team, paired differences with intervals, the measured variance reduction, and where the time goes.

**Example** (Mexico City, `uv run f1sim compare templates/strategies/one_stop_early.yaml templates/strategies/two_stop.yaml templates/strategies/soft_finish.yaml --event 2026-19-rodriguez -n 1000 --seed 20261118`; `docs/reports/2026-19-rodriguez-strategy-comparison.md`):
- **Against the model's plan** (MEDIUM to lap 29, then HARD), in team points:
  - one-stop-early −4.48 [−4.85, −4.12];
  - two-stop −0.17 [−0.63, +0.28];
  - soft-finish +3.04 [+2.55, +3.52].
- **Variance reduction:** 4.7–8.0×.
- **Run time:** inputs 37 s, then 4,000 races in 11 s with 4 workers. The same report with 2 workers.
- **The engine rewards finishing on softs** under the current model's tyre values (R-27, now confirmed in the engine).

**Test evidence:** `uv run --locked pytest -q` gives **305 passed in 187 s**, none skipped or failed. `tests/test_strategy.py` adds 9 tests.

**Limitations:**
- **Pace mode and fuel management** are not modelled.
- **Team orders stay race-wide.**
- **Contingency rules** are the 5c set; there is no undercut cover and no traffic-avoiding extension.
- **Building a race** takes about 40 s, because it recomputes every earlier race's facts.
- **Comparisons are not stored;** the report is printed or written to a file. Storage comes with the optimiser in 6b.

**Next step:** on your "continue", Stage 6b:
- the optimiser: enumeration, coarse timing, screening on common seeds, successive halving, refinement, independent then joint mode;
- the Pareto front;
- summary-only storage for screening runs, a new record kind I will describe for your approval;
- the manual-versus-optimised report under both sets of tyre costs (R-27).

### Stage 6b: the strategy optimiser (at checkpoint)

6a was committed as `b2e921e`. You then said "lets carry on".

**Built** (D-057):
- **The race strategies are scored in:** rivals that draw varied plans and react to Safety Cars, and double stacks. `f1sim compare` uses it too.
- **`f1sim optimise`:** screening, successive halving, stop laps, contingency rules, the best at each stop count, pairs, and a final evaluation on new random numbers beside your manual strategies, under both sets of tyre costs. `--save-best` writes strategy files.
- **The report:** results with paired intervals, every objective, the Pareto front, stop windows, where the time goes, what an extra stop costs, and the search log.
- **Speed:** earlier races fitted in parallel; rivals' plans decoded only when drawn.

**Example** (`uv run f1sim optimise --event 2026-19-rodriguez --manual templates/strategies/one_stop_early.yaml templates/strategies/two_stop.yaml templates/strategies/soft_finish.yaml -n 1000 --seed 20261223`; `docs/reports/2026-19-rodriguez-strategy-optimisation.md`), in team points against the model's plan:
- **Lap-time costs:** MEDIUM to about lap 35, then SOFT: +6.70 [6.31, 7.10].
- **Plan-choice costs:** MEDIUM, then HARD twice: +0.33 [0.07, 0.58].
- **The two disagree,** and each result leans on a known weakness of the model (D-057). MEDIUM to HARD with one stop is not dependably beaten.
- **Reacting to Safety Cars and VSCs** is worth about 4 points under both.

**Found on the way:**
- **One lucky plan can knock out many** after 16 simulations. The threshold now uses the t distribution, and an exhaustive screen on other seeds confirmed nothing better was lost.
- **My first report called the smallest worst-case loss "robust".** That strategy is 4.3 points worse than the model's plan under one set of costs. The report now gives the losses and no recommendation.

**Test evidence:** 314 passed, none skipped or failed. `tests/test_optimiser.py` adds 9 tests.

**Limitations:**
- **R-27 decides the answer,** and the engine makes an extra stop too cheap.
- **Tyre sets are not known** unless you import them; every stint gets a new set.
- **Pace and energy modes are not searched;** the energy values are assumed, so an optimum in them would mean nothing yet.
- **Contingency rules** are searched only for Safety Car and VSC stops.
- **One example race.**
- **Optimiser runs are not stored** until you approve a format.

**Next step:** your answer on the storage format, then Stage 7: reports, graphs, exports and experiment history.

### Stage 7a: reports, one race in detail, history (at checkpoint)

You approved the optimiser-run format and said "commit and continue". 6b was committed as `c739711`.

**Built** (D-058):
- **Stored optimiser runs** (`data/optimisations/`), in the approved format; any finalist's race can be run again and is checked against the stored row.
- **`f1sim simulate --event`:** real races, as the current model's forecast or as the race strategies are scored in.
- **`f1sim inspect`:** one race in detail: order, events, stints, stops, and where each car lost and gained time against another, by stint. It works on experiments and on optimiser runs.
- **`f1sim report`:** the aggregate report, every estimate with its interval.
- **`f1sim experiments list / show / compare`:** history over experiments, optimiser runs and backtests; paired where the random numbers are shared, Welch otherwise.

**Examples** (Mexico City, seed 20261223): `docs/reports/2026-19-rodriguez-race-forecast.md` and `docs/reports/2026-19-rodriguez-simulated-race.md`. The forecast gives Ferrari 26.63 [25.90, 27.36] points, and a win in 41.0% [38.0, 44.1] of simulations.

**Found on the way:**
- **Car pace and driver pace cancelled out** in the first race report (−63.1 s and +62.9 s). The data do not separate them, so they are one row now.
- **A data folder without the 2023–2025 race history gives other results, silently:** 13 parameters differed, among them the pit-lane loss (18.85 s against 19.57 s). The commands now warn.
- **The stored `stints` table misses a tyre change under a red flag.** The reports read stints from the laps and events instead; the table is unchanged.
- **`f1sim experiments list` crashed** on the first stored backtests, which name one model rather than a list.
- **The new optimiser-run folder was not git-ignored,** because `.gitignore` names each data folder. It is now; nothing was committed.

**Test evidence:** 340 passed, none skipped or failed. `tests/test_reports.py` adds 17 tests, `tests/test_records.py` 7 and `tests/test_cli.py` 2.

**Repeated:** the 6b optimisation at the same seed gives the published report in every number (168,192 races, 470 s with 6 workers while the tests ran). Stored, it takes 1.2 MB, as `20261223T123617Z-2026-19-rodriguez-4f3a1735`.

**Limitations:**
- **Intervals cover the number of simulations,** not what the model gets wrong.
- **No segment gains in a simulated race:** the engine runs whole laps.
- **An experiment made by an older engine** shows the time split only for the primary cars.
- **An optimiser run's race takes about 30 s to show,** because its inputs are built again.

**Next step:** Stage 7b: graphs and exports.

**At the checkpoint** you asked for my recommendations on all four questions, the commit, and 7b. So, before the commit:
- **Experiment schema 4** (D-059): four lap columns are restored on reading instead of stored; a real experiment takes 26.9 MB instead of 70.0, with identical tables. The manifest names the estimation model.
- **`README.md`:** the status lines are up to date.
- **Your GitHub edit** to `legacy/README.md` is merged locally after the commit. Nothing is pushed.
- **Test evidence for the committed tree:** 341 passed, none skipped or failed. `tests/test_experiments.py` gains the slim-table test.

### Stage 7b: graphs and exports (at checkpoint)

7a was committed as `bab663f`, and your GitHub edit merged as `c5cabd2`.

**Built** (D-060):
- **`f1sim plot`:** finishing positions, position and gap by lap, tyre stints, strategies with intervals, and calibration, as PNG or SVG. Each image carries the run's facts, and the banner when it is synthetic.
- **`f1sim export`:** a stored run or one of its races as CSV, XLSX, JSON, Parquet, report and images.
- **`f1sim segments map`:** where one team gains and loses against another along the lap, with an interval for each segment.
- **`f1sim compare --plot`.**
- **Fuller headers** on `compare` and `optimise` reports: regulations, scenario and the share of estimated parameters.

**Examples** (Mexico City, seed 20261223): images in `docs/reports/`, linked from the reports there, and the calibration of v5b in `MODEL_PERFORMANCE.md`.

**Found on the way:**
- **An engine fault from Stage 5a** (D-061). `f1sim compare` stopped because a car had passed under the Safety Car. A race re-run with a known flag time did not check that the flag had stayed where it was. Fixed: one race in 24,000 changes, and the 29,000 races of the stored records come out the same. The two backtests behind the choice of v5b were repeated and are identical.
- **Favourites may be underestimated** (R-28): 11 of v5b's 14 win forecasts above 30% came true, against 46% forecast on average. The simple baselines show the same.
- **Ferrari against Mercedes in the Mexico City race:** 0.298 s a lap faster [0.108, 0.483], while losing 80 ms on the main straight.

**Repeated:** the published optimisation at the same seed gives the same numbers throughout (168,192 races). The example report now has the fuller header.

**Test evidence:** 374 passed, none skipped or failed: 14 in `tests/test_charts.py`, 17 in `tests/test_export.py` and 2 more in `tests/test_incidents.py`.

**Limitations:**
- **The segment map is a line, not a circuit outline:** the frozen telemetry has no positions.
- **Calibration rests on 17 races,** and its intervals treat the cars of one race as independent.
- **Graphs are for light backgrounds only.**
- **Intervals cover the number of simulations,** not what the model gets wrong.

**Next step:** Stage 8: evaluation on the holdout races, calibration, sensitivity analysis and the user guide.

### Stage 8a: calibration review and sensitivity analysis (at checkpoint)

7b was committed as `82036b9`. The duplicate experiment `20261223T122855Z-2026-19-rodriguez-v5b-3c52101e` was deleted, after a check that all nine of its tables equal the one kept.

**Calibration review** (D-062):
- **The question** (R-28): why do favourites win more often than forecast?
- **The idea:** the pace errors have a few very large misses, mostly by slow cars and at wet Interlagos, and these widen the forecast of every car.
- **Three variants were declared before any result.** All pass the keep rule. The rule picks v7b: RPS −0.0002, 13 of 17 races better, and 14 of 17 with a second seed. The interval over races includes zero.
- **The idea explains little of the gap.** The favourite's average forecast rises from 42% to 46%; favourites won 65%. Under v7b's own numbers that happens in 8% of seasons.
- **You chose v7b** at the checkpoint (D-064). The strategy races use its spread too, stored runs keep the models they were made with, and the Mexico City examples were run again.

**Sensitivity analysis** (D-063), `f1sim sensitivity`, at Mexico City:
- **Ferrari's expected points** rest on car pace, its own first, then on Ferrari's tyre wear against the others.
- **The soft finish** rests on the assumed pass chance and on hard-tyre wear. Either can change the sign of its gain.

**Found on the way:** an engine fault that D-061 had left open. In one of 130,000 races the flag time flipped between two values for ever. Fixed; no stored result changes.

**Test evidence:** 389 passed, none skipped or failed.

**Limitations:**
- **The variants were tested on the races that suggested them.** Only the holdout is a clean test.
- **Most step sizes are judgements,** because pit loss, tyre wear and passing have no stated uncertainty.
- **One parameter moves at a time,** at one circuit.

**Next step:** Stage 8b, the holdout evaluation.

### Stage 8b: the holdout evaluation (at checkpoint)

8a was committed as `32718a0`. The protocol (D-065) was committed as `e25da76` before the download.

**Download**, with your permission: Las Vegas, Qatar and Abu Dhabi, 190 files (27.5 MB) from OpenF1, Jolpica and fia.com. No failures and no new FIA regulation issue. Then four Jolpica lists (D-066), also with your permission. All 2,454 cached files match their hashes.

**A fault on the way** (D-066): the stored driver list was from November and lacked a stand-in from Abu Dhabi's first practice, so the snapshot could not be built. Season lists are now refreshed after each race. Fixed and committed (`9a62729`) before any result was seen.

**The evaluation**, once, `f1sim validate holdout --final`:
- **New races:** v7b does better than on the scored races (RPS 0.090 against 0.129). The baselines improved too, so these races were easier.
- **Baselines:** v7b has the lower RPS than grid order and qualifying pace in all six races.
- **v7b or v5b:** v7b is ahead on RPS in 5 of 6 races and on win log loss in all six.
- **Favourites:** forecast 46%, 4 of 6 won. The same direction as before, not proof.
- **Leak check:** 437 logged reads, none from after a race start or from another holdout race.

**Test evidence:** 396 passed, none skipped or failed, on the new snapshot.

**Limitations:**
- **Six races** are a sanity check, and these were easier than most.
- **The holdout is used up.** A later model needs new races for a clean test.
- **The expected range** came from the whole season, although the holdout races are all from round 10 on.

**Next step:** Stage 8c: performance, README and user guide.

### Stage 8c: performance, README and user guide (at checkpoint)

8b was committed as `4e1fc85`.

**Faster, with every result unchanged** (D-067):
- **Preparing a real race:** 4.9 s instead of 12.9 s with four processes. A forecast of 1,000 races takes 18 s from start to finish.
- **The optimiser's races:** 184 a second instead of 144 on one process. The Mexico City optimisation takes 3 min 43 s.
- **Checked:** the stored backtest (69,555 numbers), 34 parameter sets, 7,200 races and one optimisation report are identical.

**The starting grid** (D-068): `f1sim grid show`, and `--grid` on `simulate`, `params` and `sensitivity`. Imported grids now do something.

**Documents:** a new `USER_GUIDE.md`, an updated `README.md` and template notes. Every offline command in the guide was run on a copy of the data, including an import and a new snapshot. The downloads (`data freeze`, `history` and `telemetry`) were not run again.

**Found while running the guide's commands:** `f1sim experiments compare` said that the inputs were the same when only the starting grid differed. Fixed, with a test.

**Test evidence:** 411 passed, none skipped or failed.

**Limitations:**
- **Six kinds of import are stored but not used** by any model: laps, stints, pit stops, weather forecasts, compound nominations and bookmaker odds. The guide says so. The bookmaker baseline of the brief is not built.
- **The six holdout races are still closed** to `simulate`, `compare` and `optimise`, although they have been scored.
- **`f1sim validate backtest` without `--models`** still runs v0 and v1.
- **`--grid` does not work on `compare` and `optimise`.**

**Next step:** your decision on those points; then version 1.0.

### After Stage 8c: the six holdout races opened (D-069)

8c was committed as `b8d7d8f`. You asked for the six held-back races to be opened.

- **They can now be chosen** in `simulate`, `params`, `sensitivity`, `compare`, `optimise` and `strategy validate`. All 23 races of the season can be forecast.
- **The model still learns nothing from them,** so every published number stays valid. `validate backtest` still refuses them.
- **Checked on all six:** `simulate` and `compare` run, the parameters equal the final evaluation's, and so do all 2,313 forecast probabilities. The optimiser was run at Madrid and Abu Dhabi, and a race of each stored run repeats exactly.

**Test evidence:** 413 passed, none skipped or failed.

**Decided by you:** the six kinds of import that no model uses are fine for version 1.0. They are stored with their source, and the user guide says that they change no result.

### Version 1.0.0

Every stage of the brief is done. On your word the version number went from 0.1.0 to 1.0.0, tagged `v1.0.0` and pushed to GitHub. Only the number changed: no model, setting or package.

**Known weaknesses in this version:** too few passes (R-25), the disagreement about tyre wear (R-27) and favourites that may be underestimated (R-28).

### Stage 9a: behind the what-if page (at checkpoint)

After version 1.0.0 you asked for a graphical interface in the browser: what-ifs first, any team, clean and simple, and something others could later use. You approved a mock-up, then a plan in three steps (D-070). This is step 1. The page itself is step 2.

**Built:** `f1sim app`. It prepares every completed race once, then answers "what if this driver had started there?" for any starter and any place. The answers are raw numbers for now.

**Measured on your computer:**
- **The first start:** 86 s to prepare all 23 races (6.6 MB). A later start takes 2.5 s.
- **An answer:** the first after 0.5 s, from 200 races; the full one, from 1,000, after 2.5 s.
- **Changing your mind:** after seven questions dropped within half a second, the eighth had its first answer in 0.7 s.

**Checked:**
- **The same numbers as `f1sim simulate`:** six answers in six races, with 1,000 races each. All 322 numbers are identical.
- **Every driver of every race:** 500 of 500 pairs answered, with no problem found.

**Found and fixed on the way:**
- **Impossible first impressions:** from very few races, a win chance could come out above the podium chance, or points just below zero. The full answers were right.
- **Workers left behind** when the app was ended from outside, about 43 MB each.
- **Two programs on one port:** Python allows it on Windows without a word. Now the second one says that the port is taken.

**Test evidence:** 427 passed, none skipped or failed.

**Limitations:**
- **There is no page yet.**
- **Only the starting place can be changed.** Car speed, tyre wear, reliability and strategies are left for later versions.
- **After a change of data or code** the next start prepares the races again.

**Next step:** step 2, the page.

### Stage 9b: the what-if page (at checkpoint)

On 2026-12-26 you said "yes, commit and build the page". This is step 2 of the plan (D-070).

**Built:** the page, by the approved mock-up. `f1sim app` opens it in your browser; with `--no-browser` it only prints the address.
- **The question** is a sentence with three lists. The grid is a picture: a click on a place moves the driver there.
- **The answer** is one sentence with its give or take, four numbers and a chart of the finishing places. It sharpens from 200 to 1,000 races while you watch.
- **A line at the bottom** says that everything is the model's forecast, the grey bars too.

**Different from the mock-up:**
- The give or take has two decimals. With one, a clear change of 0.15 ± 0.03 places read "about 0.1 places, give or take 0.1".
- The chart's values as a table, for the keyboard and for screen readers.
- When the driver you picked did not start a race, the page says so and shows the team's other car.
- A note that the average finish counts only the races the driver finishes.

**Checked in a browser** (the one in the Claude app, with the engine of Chrome and Edge):
- **The numbers:** 40 questions in all 23 races. Every number, name and bar on the page equals the server's answer.
- **The looks:** light and dark, windows from 375 to 1,000 pixels wide.
- **The keyboard:** everything works without a mouse.
- **Changing your mind:** of eight quick clicks only the last was answered.
- **Stopping the app:** the page says so, and goes on after a restart without being reloaded.

**Found and fixed on the way:**
- In a narrow window the numbers under the chart ran together.
- Going through the list of races lost the picked driver for good when they had missed one of them.
- Git may rewrite line ends on Windows. That no longer counts as a change of code, which would prepare all races again.

**Test evidence:** 437 passed, none skipped or failed.

**Limitations:**
- Firefox and Safari have not been tried.
- That your own browser opens is tested with a stand-in only.
- The three examples are the mock-up's. The README and the user guide do not mention the app yet. Both are part of step 3.

**Next step:** step 3: examples from real grid drops, the user guide and the README, then version 1.1.0.

### Stage 9c: finishing the what-if page (at checkpoint)

On 2026-12-26 you said "yes, commit and start step 3". This is the last step of the plan (D-070).

**Built:**
- **Real examples.** "Try" asks what if a driver had started where they qualified. This season 29 starters began three or more places below that, in 13 races. The page suggests three at a time: those of the chosen race, then the biggest of the season. It opens with the biggest of all, Lawson in Mexico City.
- **The user guide and the README** describe the page, with a picture.

**Found and fixed on the way:** the page said that Lawson "really started 22nd" in Mexico City. They started from the pit lane, as happened seven other times this season. The page now says so, and which place it counts as.

**Measured:** after a real grid drop, cars finished about one place higher than the model expected, compared with the other finishers (`MODEL_PERFORMANCE.md`). That is not proof, because most of them also had new engine parts. But the gain from a better start may be smaller than the page says, and the guide says so.

**Checked:**
- **The examples:** all 69 suggestions in the 23 races lead to the right question. They cover 27 of the 29 drops: São Paulo had five.
- **The wording** of all 500 real starts, eight of them from the pit lane.
- **The forecasts are unchanged:** the prepared races are identical to those before, apart from the pit-lane information.
- **The guide's command** gives the numbers in its picture: all 54 are identical.
- **The looks and the keyboard:** light at 800 pixels wide, dark at 375, and the suggestions without a mouse.

**Test evidence:** 438 passed, none skipped or failed.

**Limitations:**
- Firefox and Safari have not been tried.
- The real start is the official grid. What happens to a car after it is published is not in it.
- The wait at the pit exit after a start from the pit lane is not modelled.

**Next step:** version 1.1.0, when you say so.

### Version 1.1.0

The what-if page is finished (Stage 9, D-070). On your word the version number went from 1.0.0 to 1.1.0, tagged `v1.1.0` and pushed to GitHub.

**New since 1.0.0:** `f1sim app`, and nothing else. The model, its settings, the packages, the other commands and your stored runs are as they were.

**Known weaknesses:** those of 1.0.0 (R-25, R-27 and R-28). The first matters most on the page: a better start may be worth less than it says.
