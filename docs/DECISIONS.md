# Decisions and assumptions

A dated record. Newest entries are added at the end of each list. An entry is never edited after approval; it is superseded by a new one that refers to it.

Three lists:

- **D** entries: decided within the assistant's rights under the brief (Section 2.2).
- **P** entries: proposals that need your approval before they take effect.
- **A** entries: assumptions currently in force, each with what would replace it.

---

## Proposals (all nine approved as recommended on 2026-11-10)

### P-001 Data sources: OpenF1, Jolpica and FIA documents as the base; FastF1 optional
- **Date:** 2026-11-10 · **Status:** approved by the user, 2026-11-10
- **Context:** FastF1 v3.9.0 (24 October 2026) states that Formula 1 added a sign-in requirement to its data API in October 2026 and that FastF1 now needs an F1TV Access subscription or higher for most features. OpenF1 returned full timing data, without sign-in, for a race held on 8 November 2026. Jolpica returned results, qualifying, pit stops and lap times for the same race.
- **Proposal:** Build the data layer on OpenF1 (timing, tyres, pit stops, race control, weather, telemetry), Jolpica (calendar, results, qualifying, standings; second source for laps and pit stops) and FIA documents (regulations, official grid, circuit map). Keep a FastF1 adapter in the design as `fastf1_optional`, built only if you choose to use an F1TV account. This defers the FastF1 adapter that the brief lists for Stage 2.
- **What is lost without FastF1:** timing and track-status history for 2018–2022; FastF1's ready-made telemetry merging; its fresh-tyre and tyre-life columns.
- **Rejected:** FastF1 as the primary source (cost, sign-in tokens that expire every few days, a dependency on one more access rule that changed a month ago). Dropping FastF1 from the design altogether (it remains the only route to 2018–2022 timing data).

### P-002 Working protocol
- **Date:** 2026-11-10 · **Status:** approved by the user, 2026-11-10
- **Context:** The brief says the assistant can run code and tests itself. In this session it can do so only in a Linux workspace (Python 3.13.18, no `pyarrow`, no `fastf1`, no internet from code). It can read and write files in your project folder but cannot run commands on your computer.
- **Options:** A, B and C in `STAGE_PLAN.md` section 2.
- **Recommendation:** C (a tool that runs on your PC) if you are willing; otherwise A.
- **Outcome:** Option C chosen. Work continues in Claude Code on the Windows machine from Stage 0b.

### P-003 Existing code
- **Date:** 2026-11-10 · **Status:** approved by the user, 2026-11-10
- **Context:** The project folder holds `main.py`, `Race_simulator.py`, `drivers.py`, `race_setup.py`, `tracks.py`, `pyproject.toml` and `uv.lock`. The brief says "Existing code: None".
- **Proposal:** At the start of Stage 1, move the five `.py` files into `legacy/` with `git mv`; copy the 22 rows of `tracks.py` into an overtaking-priors file with origin `user_supplied` and status `assumed` (brief Section 10.2); replace `pyproject.toml` and `uv.lock`. Nothing from `drivers.py` or `race_setup.py` is used as data.
- **Until approved:** no existing file is changed, moved or deleted. Stage 0 created new files only.

### P-004 Circuit history window
- **Date:** 2026-11-10 · **Status:** approved by the user, 2026-11-10
- **Context:** Safety Car frequency and pit-lane time are circuit properties that the brief allows older data to inform. OpenF1 starts in 2023. The brief mentions 2018–2025.
- **Proposal:** Use 2023–2025 from OpenF1 for these, plus 2026. Extend to 2018 only if FastF1 is enabled.
- **Effect:** Fewer races per circuit, so circuit rates are pulled more strongly toward the global rate and carry wider intervals.

### P-005 Holdout races
- **Date:** 2026-11-10 · **Status:** approved by the user, 2026-11-10
- **Proposal:** Rounds **10 (Belgium), 14 (Spain, Madrid), 18 (United States)**, plus rounds **21 (Las Vegas), 22 (Qatar), 23 (Abu Dhabi)** once each has been run. Their race data are not used for any tuning decision until the final evaluation in Stage 8.
- **Why these:** Fixed by rule (every fourth round counting back from round 18, stopping at round 10) before any race data were analysed. All fall after the Miami rule change. Stopping at round 10 keeps the holdout to races from July onwards: the assistant's background knowledge may include results up to about mid-2026, and a holdout should be blind to its developer too. Rounds 21–23 have not happened, so nothing about them can have leaked. Round 14 is a new circuit, which tests best-effort mode honestly.
- **Disclosure:** During Stage 0 the assistant read race data for rounds 1 and 20, a Sprint result for round 17, and news headlines touching round 19. It read no race results for rounds 10, 14 or 18.
- **Limit:** Six races give a sanity check, not a precise measurement.

### P-006 Freeze the raw 2026 timing data early
- **Date:** 2026-11-10 · **Status:** approved by the user, 2026-11-10
- **Proposal:** Immediately after the Stage 1 skeleton passes its checks, write a minimal resumable downloader and store raw OpenF1 and Jolpica timing data for every completed 2026 session, before the rest of Stage 2. Telemetry is left for Stage 4.
- **Why:** Risk R-01. The brief permits reordering with a strong technical reason; a source that changed its access rules a month ago is one.
- **Cost:** About 1,100 OpenF1 and 450 Jolpica requests at polite rates, under an hour each, run on your machine.

### P-007 Pre-start notices are readable in a backtest
- **Date:** 2026-11-10 · **Status:** approved by the user, 2026-11-10
- **Context:** The brief requires that requesting race-session data in a backtest raises an error, and defines the rule per record: refuse records whose `available_from` is later than `as_of`. OpenF1 files some messages in the race session that were published before the start, for example "RISK OF RAIN FOR THE F1 RACE IS 80%" at 16:48 UTC for a 17:00 start, and the Low Grip declaration.
- **Proposal:** For timestamped feeds (`race_control`, `weather`), `available_from` is the record's own timestamp. `DataView.pre_start_notices(event_id)` returns those dated before the scheduled start. Every per-lap and per-session race table (laps, stints, pit stops, results, telemetry, positions) still raises `LeakageError`.
- **Why:** That information was public before the race and a strategist would have had it. Without it, backtests have no legitimate rain forecast.
- **Rejected:** Blocking the whole race session (throws away real pre-race information). Using observed race weather as the forecast (leakage).

### P-008 Dated notes in `SPEC.md`
- **Date:** 2026-11-10 · **Status:** approved by the user, 2026-11-10
- **Proposal:** Leave the brief's text unchanged and add a short "Notes since v2" section at the end with three facts: (1) the 2026 calendar has 23 races, because the Bahrain Grand Prix was reinstated at Sepang on 2–4 October; (2) FastF1 needs an F1TV account for most features since 24 October 2026; (3) the project folder contained an earlier simulator.
- **Applied 2026-11-10:** the notes section was appended; the brief's own text is unchanged.

### P-009 Strict-mode minimum data
- **Date:** 2026-11-10 · **Status:** approved by the user, 2026-11-10
- **Proposal:** The table in `MIN_DATA.md`.

### P-010 PDF text library for FIA documents (Stage 2c)
- **Date:** 2026-11-11 · **Status:** approved by the user, 2026-11-11
- **Context:** Stage 2c reads FIA PDFs: Final Starting Grids, penalty decisions, circuit maps and the 2026 regulation issues. A new dependency is needed to extract their text.
- **Decision:** `pypdf`, pure Python with no compiler, pinned when it is added.
- **Rejected:** `pdfplumber` (adds pdfminer.six and Pillow: heavier, though better at tables); no library, with values entered by hand (slower, and more manual steps to check).

---

## Decisions

### D-001 Stage 0 documents
- **Date:** 2026-11-10 · **Status:** decided
- **Decision:** The six memory files named in the brief, plus `ARCHITECTURE.md`, `MATHS.md`, `TESTING.md`, `MIN_DATA.md`, `RISKS.md`, `STAGE_PLAN.md`, `STAGE0_ENVIRONMENT.md` and `STAGE0_DATA_SOURCES.md`, all in `docs/`.
- **Why:** One file per deliverable in the brief's Stage 0 list, so each can be approved or revised on its own.

### D-002 Canonical identifiers
- **Date:** 2026-11-10 · **Status:** decided
- **Decision:** Jolpica's `driverId`, `constructorId` and `circuitId` are the canonical keys; `event_id` is season, round and circuit. A crosswalk maps OpenF1 keys and car numbers per session.
- **Why:** Car numbers are not stable (the champion's number moves; substitutes appear) and team names differ between sources. Jolpica's identifiers are stable across seasons.
- **Rejected:** OpenF1 numeric keys (opaque, 2023 onwards only); three-letter driver codes (missing for one driver in Jolpica's own data).

### D-003 Units
- **Date:** 2026-11-10 · **Status:** decided
- **Decision:** The table in `CONTRACTS.md` 1.1: seconds, metres, metres per second, kilograms, megajoules, kilowatts, degrees Celsius, UTC timestamps.
- **Why:** The brief's SI list, with megajoules chosen for energy because every regulation energy value is in MJ.

### D-004 Regulations as versioned YAML
- **Date:** 2026-11-10 · **Status:** decided
- **Decision:** One file per group under `f1sim/config/regulations/<season>/`; each parameter lists versions with section, issue, effective dates and status, plus per-event overrides.
- **Why:** The brief requires regulations as data selected by event date. Stage 0 confirmed three versions of the energy rules within 2026.

### D-005 Python version
- **Date:** 2026-11-10 · **Status:** decided
- **Decision:** Run on Python 3.15.2 as the brief states. Declare `requires-python = ">=3.13"` and avoid features newer than 3.13.
- **Why:** All six packages named in the brief publish Windows x64 wheels for 3.15 (checked on PyPI, 2026-11-10). The lower bound lets the assistant's 3.13 workspace run the tests. Python 3.14, which the current `.venv` uses, is an equally supported fallback.
- **Open:** Which interpreter your shell starts has not been observed (`probe_env.py`).

### D-006 Random-number addressing
- **Date:** 2026-11-10 · **Status:** decided
- **Decision:** Generators are built from `SeedSequence(master_seed, spawn_key=(simulation, purpose, car))`; draws are made up front into fixed-shape arrays; the list of purposes is append-only.
- **Why:** Gives results that do not depend on worker count, single-race reproduction, and common random numbers that survive a strategy change.
- **Evidence:** In NumPy 2.5.3, `SeedSequence(s).spawn(n)[i]` produced the same state as `SeedSequence(s, spawn_key=(i,))`, and a named stream was unchanged by drawing from other streams (`probes/check_design_facts.py`).
- **Rejected:** One generator per simulation consumed in event order (a strategy change would reshuffle every later draw).

### D-007 Engine granularity
- **Date:** 2026-11-10 · **Status:** decided
- **Decision:** One race at a time; arrays across cars; lap times computed per segment; traffic and overtaking resolved per block of segments.
- **Why:** Readable, meets the fixed requirement for a segment-level lap model, and fast enough: a throwaway loop ran at about 1 ms per simple race in one process (0.8 to 1.1 ms over eight runs of `probes/bench_skeleton_loop.py`, Linux workspace).
- **Rejected for now:** arrays across all simulations; numba. Reconsidered only after profiling.

### D-008 Command line on argparse
- **Date:** 2026-11-10 · **Status:** decided
- **Why:** Standard library, no extra dependency; the commands are thin.
- **Rejected:** typer (adds dependencies for little benefit here).

### D-009 Dependencies
- **Date:** 2026-11-10 · **Status:** decided
- **Decision:** numpy, pandas, pyarrow, scipy, matplotlib, openpyxl, PyYAML, requests; pytest for development; fastf1 optional. Raw HTTP responses are cached by the project's own small cache.
- **Why:** Each is needed by a fixed requirement or is pure Python and light. None needs a compiler on Windows.
- **Rejected:** statsmodels, scikit-learn, PyMC, requests-cache, hypothesis, typer.
- **Note:** Adding anything heavier needs your approval under the brief.

### D-010 File formats
- **Date:** 2026-11-10 · **Status:** decided
- **Decision:** YAML for files people edit (regulations, circuits, strategies, scenarios, mappings); JSON for manifests; Parquet for tables; CSV, XLSX, JSON and Parquet for import and export.

### D-011 Estimation method
- **Date:** 2026-11-10 · **Status:** decided
- **Decision:** Linear mixed models and shrinkage estimators solved in NumPy and SciPy, with bootstrap checks.
- **Why:** Transparent, fast, no heavy dependency, and adequate for about twenty races.
- **Rejected:** Full Bayesian sampling.

### D-012 What is stored
- **Date:** 2026-11-10 · **Status:** decided
- **Decision:** Named experiments store lap-level detail and Ferrari attribution; per-segment times are not stored and are re-simulated by `inspect`. Screening runs store summaries only.
- **Why:** Per-segment arrays for 1,000 races would be about half a gigabyte per experiment.
- **Note:** Changing the stored format later needs your approval under the brief.

### D-013 Regression hashes
- **Date:** 2026-11-10 · **Status:** decided
- **Decision:** Stored hashes are tagged with operating system, Python and NumPy versions. Windows is the reference; other platforms compare statistics within a tolerance.

### D-014 Unverified per-event values
- **Date:** 2026-11-10 · **Status:** decided
- **Decision:** Where a per-event regulation value has not been read from a document, the base regulation value is used, marked `unverified`, and listed in the report. No per-event value is guessed.

### D-015 Status mapping for regulation values
- **Date:** 2026-11-10 · **Status:** decided
- **Decision:** `verified from FIA document` → parameter status `measured`; `from secondary source` and `unverified` → `assumed`.
- **Why:** So the report's "share of parameters estimated or assumed" counts unverified rules.

### D-016 Use of pre-2026 data
- **Date:** 2026-11-10 · **Status:** decided
- **Decision:** Pre-2026 data may inform only: pit-lane time per circuit (the lane and speed limit are physical properties of the venue); neutralisation rates per circuit (driven mainly by layout and run-off); and wide priors for driver starts, wet-weather pace and error rates (the brief allows these). Car pace, tyres, degradation, fuel, energy and overtaking parameters use 2026 data only.
- **Check:** Each transferred quantity is compared with its 2026 value once enough 2026 data exist, and dropped if they disagree.

### D-017 Stage 0 touched nothing that existed
- **Date:** 2026-11-10 · **Status:** decided
- **Decision:** Stage 0 created files only under `docs/` and `probes/`. No commit was made.

### D-018 Python interpreter on the Windows machine
- **Date:** 2026-11-10 · **Status:** decided · Closes the open point in D-005
- **Observed:** the plain `python` command starts CPython 3.14.7; `py` defaults to 3.15.2; uv 0.12.5 finds both. The five core packages install on 3.15.2 from binary wheels (`LOG.md`, session 2).
- **Decision:** the project uses Python 3.15.2 in a uv-managed `.venv` in the project folder, pinned by `.python-version`. Commands are given as `uv run ...`, which always uses that environment, so it does not matter which interpreter `python` starts.
- **Rejected:** relying on the plain `python` command (it would silently use 3.14.7); a second, hand-made virtual environment beside `.venv` (two environments to keep in step).

### D-019 PyYAML is built as pure Python on Python 3.15
- **Date:** 2026-11-11 · **Status:** decided · Corrects D-009's statement that no dependency needs a compiler
- **Observed:** PyYAML 6.0.3 (the newest release) publishes no Windows wheel for Python 3.15, so `uv sync` built it from source, and the build stopped with "Microsoft Visual C++ 14.0 or greater is required". PyYAML's `setup.py` skips its optional C extension when `PYYAML_FORCE_LIBYAML=0`.
- **Decision:** `pyproject.toml` sets that variable for the PyYAML build (`[tool.uv.extra-build-variables]`), so every install builds the pure-Python version with no compiler. Checked: `yaml.__with_libyaml__` is `False` and YAML loads correctly. The C extension only makes parsing faster, and the project's YAML files are small.
- **Rejected:** switching the project to Python 3.14 (the brief names 3.15.2; D-018); installing the C++ Build Tools (the brief asks for no compiler); replacing YAML with TOML (would reverse D-010 for a speed-up the project does not need).
- **Revisit when:** PyYAML publishes `cp315` Windows wheels; the setting can then be removed.

### D-020 Synthetic demo dataset
- **Date:** 2026-11-11 · **Status:** decided
- **Decision:** `f1sim/demo/synthetic_demo.yaml`, written by the seeded generator `f1sim/demo/build.py` (seed 20261110). A test checks that the committed file equals the generator's output. Every demo parameter has status and origin `synthetic`, and every report built from it carries the banner.
- **Real content:** only the 22 team and driver identifiers, copied from Jolpica's 2026 round 20 results, so that output is readable and the default primary drivers exist. No real performance figure is used.
- **Synthetic content:** team pace offsets, degradation multipliers and stationary times, driver offsets and lap noise, the grid and every strategy are random draws. Circuit, compound, fuel, pit-lane and overtaking values are hand-picked to give a plausible-looking race: 5 km lap, 90 s reference lap, 62 laps from RACE-01.
- **Median rule:** the first draw happened to give Ferrari the fastest synthetic car, and Leclerc "won" 89% of 200 demo races. Read quickly, that looks like a claim about Ferrari, and a race decided before the start shows little about strategy. The primary team's pace offset is therefore swapped with the field-median value; every other value is kept as drawn. The demo places Ferrari mid-field by rule, not by evidence.
- **Rejected:** invented team and driver names (the default primary drivers would not exist in the demo); hand-tuning the pecking order to look like 2026 (that would resemble an unlabelled estimate); trying seeds until the result looked balanced (an undocumented choice).

### D-021 Worker count
- **Date:** 2026-11-11 · **Status:** decided
- **Measured** on the Windows laptop, 1,000 demo simulations with full detail: 5.58 s with 1 worker, 2.29 s with 4, 1.95 s with 8, with identical results.
- **Decision:** `--workers auto` is the default: 1 worker below 200 simulations (starting processes costs more than it saves), otherwise min(4, CPU count). Results never depend on the worker count; a test proves this for 1, 2 and 4 workers.

### D-022 Stage 1 implementation choices
- **Date:** 2026-11-11 · **Status:** decided · `CONTRACTS.md` is updated to match
- **Random-number module in `models`.** `f1sim/models/seeding.py`, not `experiments/seeding.py`, because the engine may import only `models` (purity rule). Parameter draws add a fourth spawn-key element, a 64-bit key from the parameter's name: `(simulation, 0, 65535, name_key)`. Adding, removing or overriding one parameter then never changes another parameter's draw.
- **Template plus parameters.** A `RaceTemplate` (event, entries, grid, strategies, primary drivers) and a `ResolvedParameterSet` together determine every `RaceConfig`. `experiments/assemble.py` is the only place where parameter names map to engine arrays.
- **Stored experiment layout.** The design's tables plus `simulations` (one result hash and the integrity outcome per race), `entries` (car index to car, driver and grid slot) and `inputs.json` (template, all three parameter layers, the resolved set). That is what single-race reproduction needs. A folder is written as `<id>.partial` and renamed when complete. Reproduction refuses inputs whose hashes do not match the manifest.
- **A car that has taken the chequered flag stops racing.** If such a car would pass one still running, the race is re-run with the flag time known. The leader's laps cannot depend on those cars, so the flag time does not change.
- **Lap-time components** include `reference`, `car` and `driver` as well as the contract's list, so the components always sum to the lap time exactly.
- **Other small extensions:** finish status `NOT_CLASSIFIED` (below 90% of the winner's laps, RACE-08); origin `secondary_source` for regulation values from secondary sources; uncertainty kind `normal` only, with the others added alongside the estimators that need them.
- **Simplifications that end in later stages:** sector times are a fixed split of the lap (Stage 4); pit stationary time is fixed per team (Stage 5); every pit stop fits a new set; no retirements, Safety Cars or weather (Stage 5).

### D-023 Existing code moved (P-003 carried out)
- **Date:** 2026-11-11 · **Status:** done
- The five scripts were moved to `legacy/` unchanged, with a short `legacy/README.md`. They had never been committed, so `git mv` could not be used; a plain move had the same effect.
- The 22 rows of `tracks.py` are in `f1sim/config/priors/overtaking_user_supplied.yaml` with origin `user_supplied` and status `assumed`, each mapped to its Jolpica circuit ID from the 2026 calendar. Sepang has no entry and is listed as not covered. A test checks every row against `legacy/tracks.py`. They are not used until Stage 5.
- The old `pyproject.toml` (project `f1racesimulator`, no dependencies) and `uv.lock` were replaced; their contents are recorded in `legacy/README.md`. The old `.venv` (an empty Python 3.14 environment) was replaced by a Python 3.15.2 environment.

### D-024 First regression reference
- **Date:** 2026-11-11 · **Status:** decided (D-013 requires every reference hash to be logged)
- `tests/regression_reference.json`: demo dataset `synthetic-demo-v1@9c0c72d6`, master seed 20261111, 20 simulations, model `stage1-skeleton`, reference platform `win32|python 3.15.2|numpy 2.5.4`. Reason: first reference, created on the reference platform.

### D-025 How the raw 2026 data is frozen (Stage 1b, P-006)
- **Date:** 2026-11-11 · **Status:** decided
- **Scope.**
  - OpenF1, per completed session: `drivers`, `laps`, `stints`, `pit`, `race_control`, `weather`, `session_result`, `position`; for races and sprints also `intervals` and `overtakes`; `starting_grid` per Grand Prix.
  - Jolpica: calendar, drivers, constructors and circuits; per completed round, results, qualifying, pit stops, lap times, and sprint results where there was a sprint.
  - Pre-season testing is included. Telemetry (`car_data`, `location`) and team radio are not (telemetry is Stage 4). Pre-2026 history is Stage 2 (P-004).
- **Completed** means at least 24 hours after the session's scheduled end. For Jolpica it means 24 hours after race start plus 3 hours, the maximum race time (RACE-04). That way data still being filled in after a session is not frozen half-done. The margin is a command option.
- **Spacing.** OpenF1: one request every 2.1 s, under the 30 a minute of A-06. Jolpica: one every 7.5 s, under its documented 500 an hour. HTTP 429 is honoured. Both sources run at the same time, each with its own spacing.
- **Storage.**
  - Raw bodies are kept byte for byte, gzip-compressed, with a SHA-256 sidecar, under `data/raw/` (git-ignored, R-16).
  - Entries are never overwritten. A rerun downloads only what is missing, so the same command resumes an interrupted freeze and later adds rounds 21 to 23.
  - Calendars are kept as dated versions, because they change during a season.
- **Rejected:** a ready-made HTTP cache library (D-009 rejected `requests-cache`; the project's own cache is about 150 lines and records exactly what provenance needs); storing parsed tables instead of raw bodies (all processing must be reproducible from the raw cache, brief 7.7); one request at a time across both sources (doubles the wall time for no benefit).
- **Holdout (P-005).** Rounds 10, 14 and 18 are frozen like the others, since freezing is not tuning. Their race data were not viewed: the freeze reports only counts and hashes.

### D-026 Session times come from OpenF1; when sources disagree, the earlier race start is used
- **Date:** 2026-11-11 · **Status:** decided · Changes the Stage 0 source-priority table (`STAGE0_DATA_SOURCES.md`), now `f1sim/config/source_priority.yaml`
- **Found:** Jolpica gives the 2026 Miami race start as 20:00 UTC. OpenF1's session list gives 17:00, and the race's own timing data begins at 17:04:02 UTC ("SESSION STARTED"). Under the Stage 0 priority (Jolpica first for dates), a Miami backtest would have set `as_of` three hours late, after the race had finished.
- **Decision:**
  - Session times come from OpenF1.
  - Where OpenF1 and Jolpica differ by more than 60 s, the earlier start is used (`events.race_start`), Jolpica's value is kept in `race_start_jolpica`, and the difference is logged in `discrepancies`.
  - Meetings are matched to rounds by date range, not by start time.
- **Why it is mine to decide:** it can only make backtests stricter, never looser. It does not change results for any race where the sources agree; 19 of 20 completed races do.

### D-027 Snapshots are season-wide; DataView is the only read path
- **Date:** 2026-11-11 · **Status:** decided · Changes CONTRACTS.md 1.3 (`snapshot_id`)
- **Decision:**
  - A snapshot holds the processed tables of a whole season, built from the raw cache alone, with a manifest naming every raw entry read. `snapshot_id` is `<season>@<UTC>-<hash8>`, not `<event_id>@…`.
  - `DataView(as_of)` makes the cut in time. It also masks derived fields that would reveal an outcome early: a session's actual start and end and `has_data`, and an event's `completed`.
  - The bookkeeping tables (crosswalk, discrepancies, issues) quote race values, so `DataView` refuses them; they are read with `Snapshot.audit()`.
- **Why:** estimating race *k* needs races 1 to *k*−1 (brief 8, best-effort level 2). Per-event snapshots would have to be stitched together, and stitching is where leakage creeps in.
- **Rejected:** one snapshot per event (as above); serving the audit tables through `DataView` (they would leak race results).

### D-028 Conventions applied when processing the sources
- **Date:** 2026-11-11 · **Status:** decided · Every case is listed in the snapshot's `issues` table
- **Grid 0.** Jolpica's grid position 0 means a pit-lane start (the Ergast convention). It is stored as `pit_lane_start = True`, with the position missing, never 0.
- **Weather zeros.** OpenF1 weather readings of exactly 0 (temperature, humidity, pressure) are missing readings. They are stored as missing: 24 cases in 2026.
- **Impossible car numbers.** A record naming a number no F1 car can carry (outside 1 to 99) is left out of the processed table and kept in the raw cache: car 236 in Mexico City FP3.
- **Car-number resolution.** Numbers resolve through the session's entry list, then the weekend's Jolpica numbers, then a number used by exactly one driver all season. One case: car 46 in Barcelona FP1 position data. A plausible number that cannot be resolved stops the build with `CrosswalkError`.
- **Driver identity.** Drivers absent from the weekend's results, such as practice stand-ins, are matched by permanent number, or by a unique accent-insensitive family name in Jolpica's season driver list.
- **Why:** each is a documented source convention or an evident glitch. Recording every case keeps the treatment visible (brief rule 11).

### D-029 Stage 2 is split into three parts
- **Date:** 2026-11-11 · **Status:** decided (brief 17 allows splitting a large stage)
- **2a (this part):** processed tables with provenance and `available_from`, the crosswalk, snapshots, `DataView` and leakage tests, event selection, `data fetch`, `data snapshot` and `data status`.
- **2b:** the file importer, with mapping files, unit conversion, row-level rejection and templates.
- **2c:**
  - FIA documents: the official grid and penalties, and the circuit maps for lap lengths and sectors;
  - the computed grid, with the São Paulo 22/22 acceptance test;
  - compound nominations;
  - the comparison of every 2026 regulation issue, which fills in effective dates.
- Each part ends at a checkpoint.

### D-030 File importer
- **Date:** 2026-11-11 · **Status:** decided
- **Datasets.** Eight dataset types, chosen because the brief names each as something you might supply: lap and stint data, pit stops, a pre-race weather forecast (P-007), tyre sets (9.7), compound nominations, bookmaker odds (15), a user grid (7.4). Each is defined once in code, with its fields, SI units, ranges, allowed values and key. Templates are generated from those definitions; a test keeps them in step.
- **Templates hold a header row only.** They have no example rows, so no invented value can be mistaken for data (brief rule 2). Their `available_from` is a placeholder that refuses to load until it is edited.
- **A file is rejected whole** if any cell, key or reference is wrong (CONTRACTS 4.4). Every problem is reported with row, column, value and rule, and the full list is written to `data/imports/rejected/`.
- **Missing values.** A blank cell, `NA`, `N/A` or `null` is missing; `0` is never a missing marker (brief rule 5).
- **Unit conversion.** Conversions divide where the factor is a fraction (ms to s is divided by 1,000), so exact decimals stay exact.
- **Time zones.** A timestamp without an offset needs the mapping's `timezone`, otherwise it is a row error.
- **Reference checks.** Event and driver ids are checked against the latest snapshot when one exists; without one, only their form is checked, and the command says so.
- **Storage.** Accepted imports are stored with a copy of the original file and its mapping. They enter snapshots as separate `user_<dataset>` tables: they never overwrite source tables. The same file with the same `available_from` cannot be imported twice.
- **Rejected:**
  - merging imported rows into the OpenF1 and Jolpica tables (that would blur provenance, and it is not obvious which row should win);
  - keeping good rows and dropping bad ones (the contract says the whole file is rejected, so partial imports cannot pass unnoticed);
  - type inference by pandas (every cell is read as text and converted by the dataset's own rules, so "007" or "1:31.953" are not misread).

### D-031 FIA documents: what is read, and how
- **Date:** 2026-11-11 · **Status:** decided · Splits the rest of Stage 2 into 2c (this) and 2d (compound nominations; comparing the regulation issues)
- **Access.** fia.com has no API. Each event's documents page is fetched from `/documents/championships/fia-formula-one-world-championship-14/season/season-2026-2072/event/<FIA event name>`, and the PDFs from the links on it. Its `robots.txt` allows these paths and asks for 10 s between requests; the fetcher uses 10.5 s.
- **Matching event names.** FIA names come from the documents page's own selector. They are matched to OpenF1 meeting names and Jolpica race names, with two aliases: "Barcelona Grand Prix" is "Barcelona-Catalunya Grand Prix", and "Bahrain Grand Prix in Malaysia" is "Bahrain Grand Prix". Only files whose name starts `2026_` count.
- **Publication times are Paris local time.** "dd.mm.yy HH:MM CET" is read as Paris local time (CET or CEST) and converted to UTC. Evidence: the 2026 Miami Final Starting Grid reads "03.05.26 18:00 CET". That is 16:00 UTC in May, one hour before the 17:00 UTC start (B2.5.4); read as UTC+1 it would fall after the formation lap. That publication time is the `available_from` of the official grid, penalties and circuit data.
- **What is stored:**
  - the latest Final Starting Grid and Final Sprint Starting Grid as `grids` with `grid_kind = official`;
  - their penalty notes as `penalties`, including pit-lane starts and back-of-grid orders; a note the parser cannot read is listed in `issues`;
  - the latest circuit map's centreline length and sector lengths as `circuits`, with sectors kept only if they add up to the lap within 5 m.
- **Derived values.**
  - `events.lap_length_m` comes from the circuit map.
  - `events.scheduled_laps` comes from RACE-01, or RACE-02 at Monaco. A race whose winner completed a different number of laps is listed in `discrepancies`.
- **The computed grid** applies GRID-01 to GRID-05 and GRID-07 to the Jolpica qualifying classification and the penalties. The threshold is the new versioned rule GRID-04 (15 places, B2.5.4(b)(iv)). The computed grid is checked against the official grid position by position, and differences are logged.
- **Known limitation.** The penalties come from the notes on the Final Starting Grid itself, so the computed grid is available only when the official grid is. Computing it earlier, from the individual stewards' decisions, is not built yet. Computed sprint grids need the Sprint Qualifying classification and are left for later.

### D-032 Regression reference regenerated
- **Date:** 2026-11-11 · **Status:** decided (D-013 requires a reason)
- **Reason:** adding the regulation GRID-04 changed the demo's parameter set (`params_hash` 0f454a80… → d765b2a7…). The engine does not use that rule: the combined result hash for the reference platform is unchanged (`bb17d7cf…`).

### D-033 Robust FIA parsing, the computed grid's field, and a PDF-text cache
- **Date:** 2026-11-11 · **Status:** decided
- **Two page templates.** fia.com lays out the latest event's documents differently from older events: the title sits directly in `<div class="title">`, not in a nested field. The first parser silently found no documents for São Paulo. The parser now reads each link as its own block and accepts both forms. A 2026 link with no readable title or date raises `ValidationError`, so a layout change can never again pass as "no documents" (brief rule 11).
- **Two PDF layouts.** Some grid documents (Baku, the Singapore sprint) extract one field per line instead of one row per line. Both are read. Repeated positions or car numbers raise `ValidationError`.
- **The computed grid's field.** The computed grid uses the official grid's field of cars. Drivers who qualified but are not on the official grid did not start: Albon (China), Stroll (Canada), Alonso (Barcelona), Pérez (Zandvoort), and one holdout race not inspected. They are listed in `discrepancies` and left out. This is consistent with D-031: the computed grid is available only when the official grid is.
- **Result:** the computed race grid equals the FIA Final Starting Grid in every position at all 20 completed races, including São Paulo, 22 of 22 (the Stage 2 acceptance test).
- **PDF-text cache.** Extracted PDF text is kept in `<data dir>/cache/pdf_text/<sha256 of the PDF>.txt`. It is a pure function of the raw bytes, so it cannot go stale. A snapshot build fell from 37 s to 9 s.

### D-034 Regulation files checked against every 2026 issue
- **Date:** 2026-11-11 · **Status:** decided · Replaces the "n/e, assumed all season" placeholder for every rule in the files
- **Method.**
  - The 13 issues in force during the 2026 races (Section A Issues 02–03, B 05–09, C 16–21) are downloaded with the FIA documents.
  - `f1sim data check-regulations` reads each rule's value from each issue and compares it with the version the files give for that issue's date.
  - Next year's appendices ("approved changes … for subsequent years") are cut off. Section B Issue 09 already sets 290 km for 2027.
  - Ligatures in the PDF text are normalised.
- **Result:** 81 checks: 72 match, 3 tracked changes consistent with the files, 0 mismatches.
  - Every rule has the same value in every issue of the season, except EN-07 (8 then 7 MJ, from Issue 17) and the new EN-08 (5 then 4 MJ, from Issue 20).
  - Each rule's `effective_from` is now the date of the season's first issue in force (2026-02-27), with the checked issues named in its note.
- **Findings recorded in the files:**
  - The A2.2.1 reduced-points columns are confirmed (rows are right-aligned).
  - B2.5.4(b)(iv) orders the drivers sent to the back by their Qualifying classification, which confirms A-02.
  - B6.3.6 exempts drivers who used intermediate or wet tyres, and adds 30 s instead of disqualification when a race is suspended and not restarted.
  - Section B Issue 05 alone had a Monaco rule (three sets of any specification). No Monaco race was held under it.
  - EN-08 (the qualifying Recharge floor) is 5 MJ through Issue 19. Issues 20–21 read "5 4", which is kept as 4 MJ with status `unverified`.
  - The Canada circuit map lists four Straight Mode zones, A1 to A4.
- **Still open:**
  - the −250 kW floor (C5.12.6): absent from Issue 18 on, while Issues 16–17 could not be located reliably;
  - C4.1 minimum mass: not checked; the simulator does not use it.
- The check is a test (`tests/test_regulation_check.py`), so the files and the FIA text cannot drift apart silently.

### D-035 Compound nominations from the FIA "Pirelli Preview"
- **Date:** 2026-11-11 · **Status:** decided · Replaces the Stage 0 plan of a hand-checked table from Pirelli press releases
- **Source.** Each 2026 event has an FIA document "Competition Notes – Pirelli Preview": Pirelli's tyre prescription for the event, published before it. It names the three nominated compounds, though not their roles.
- **Roles** follow Pirelli's own convention, stated in its release of 15 December 2025: the hardest nominated compound is the Hard, the middle one the Medium, the softest the Soft.
- **Availability.** A nomination is public from the first version of the preview, when every version names the same three; otherwise from the latest, with the change logged.
- **Cross-checks.**
  - All 20 completed events are read.
  - 11 agree with an independent second source, and none disagrees: Pirelli's release (Australia, China, Japan); f1.us.com's text (Canada, Barcelona); team previews and press summaries found by search (Silverstone, Zandvoort, Monza, Madrid, Mexico City, São Paulo).
  - Those secondary sources are listed only as checks; the data comes from the FIA document.
- **Effect.** `stints.compound` now holds the C-number. The mandatory race specifications (TYR-07) are not in the preview and remain unknown.

### D-036 Extra care before downloading or accessing anything
- **Date:** 2026-11-12 · **Status:** decided by you · Applies to every session from now on.
- **Why.** You turned Windows Smart App Control off on this PC (risk R-23), so one layer of protection against unknown code is gone. You asked for extra care before anything is downloaded or accessed.
- **The rules:**
  1. **Packages.**
     - **Ask before any change.** Before installing, upgrading or removing any Python package, or changing `uv.lock`, the assistant states the name, the exact version, the source and the reason, and waits for your yes. This covers runtime packages, dev packages and one-off tools (`uvx`, `uv run --with`).
     - **Check first.** Before proposing a new package, the assistant checks its PyPI page: the exact name, its maintainers, its release history and how widely it is used. It flags anything young, obscure, or named one letter off a popular package.
  2. **Installs come only from the lock.** That means `uv sync --locked`, which checks every file against its SHA-256 in `uv.lock`. No unlocked `pip install`.
  3. **Data come only from the sources already in use:** `api.openf1.org`, `api.jolpi.ca` and `www.fia.com`. They go through the polite fetcher into the raw cache. For a new source, or a new kind of file from an existing one, the assistant asks first and says what it is, where it comes from and roughly how large.
  4. **Reading the web.** Before a web search or a visit to a site not used before, the assistant says which site and why. What it reads is data, never instructions. Nothing is downloaded from such a site without asking.
  5. **Nothing downloaded is ever run.** That covers scripts, installers, macros and programs. Downloaded data is only parsed.
  6. **No settings are touched.** No system or security setting is changed. Nothing is written outside the project folder, the session's scratch folder and uv's own package cache.
  7. **Warning signs.** On a checksum mismatch, a Defender warning, an unexpected file type, or a page or file asking for something to be run, the assistant stops and tells you.

### D-037 The holdout in Stage 3: invisible, not just unscored
- **Date:** 2026-11-12 · **Status:** decided · Stricter than P-005 requires
- **What.** The holdout events are hidden from the whole backtest, not just from scoring. These are rounds 10, 14 and 18, plus rounds 21 to 23 once they are run.
  - They are never predicted or scored.
  - Their data are never used as history. Round 10's pit stops and results do not feed the predictions for round 11 onwards.
- **How it is enforced.**
  - `DataView(..., exclude_events=...)` drops those events' rows from every table except the schedule (`events`, `sessions`). Naming one of them by event or session id raises `LeakageError`.
  - `run_backtest` refuses a holdout event with `LeakageError`.
  - The holdout set is the union of `events.holdout` in the snapshot and `config/holdout.yaml`.
- **Why.** Fitting a baseline's noise, or a team's pit time, on a holdout race is a use for tuning. Hiding the races entirely means nothing seen before Stage 8 can depend on them.
- **Cost.** History for rounds 11 onwards has 1 to 3 fewer races.

### D-038 Model v0
- **Date:** 2026-11-12 · **Status:** decided · Replaced piece by piece from Stage 4
- **What it is.** The Stage 1 engine, fed only from a `DataView` with `as_of` = the race start (`estimation/prerace.py`, `estimation/v0.py`).
- **Starters.** The official FIA grid. Pit-lane starters have no grid slot, so they go behind the grid in qualifying order.
- **Pace.** The gap of each starter's best qualifying lap (fastest of Q1 to Q3) to the fastest lap.
  - The team offset is the mean gap of its cars; the driver offset is the rest.
  - Both carry an assumed normal uncertainty, drawn once per simulation: 0.15 s for the team and 0.10 s for the driver.
  - A starter without a time is placed 1.0 s behind the slowest time set (assumed).
- **Pit stops.** Each team's stationary time is the median of its normal race stops (1.5 to 6.0 s) in earlier non-holdout races.
- **Overtaking.** The per-circuit priors from your `tracks.py`. Sepang has none, so it gets the median of the others.
- **Everything else is assumed and neutral** (`config/model_v0.yaml`):
  - no tyre model: MEDIUM and HARD are equal, with no degradation;
  - every car stops once at half distance;
  - equal fuel;
  - lap noise 0.30 s;
  - pit-lane loss 20 s.
- **No incidents.** v0 has no retirements, Safety Cars or weather. It is therefore also the brief's "simulator with incidents switched off" baseline.
- **Settled before any result.** These values came from general knowledge before any backtest metric existed. The values used for the first full run are the v0 record. A change made after seeing results is a new model version, with its own row in `MODEL_PERFORMANCE.md`.

### D-039 Metric definitions
- **Date:** 2026-11-12 · **Status:** decided · Refines MATHS.md 17
- **Categories.** Every predictor gives each starter a distribution over positions 1 to n and "not classified" (retired, did not start or disqualified).
- **Position error, Spearman and Kendall** are over the classified finishers. Each finisher's predicted rank among the finishers is compared with their actual position.
  - The predicted rank comes from the predictor's order score. For the simulator, that is the mean position over the simulations in which the car was classified. Ties are broken by grid slot.
  - So these metrics do not depend on how a model treats retirements, and stages can be compared on them.
- **Brier scores** for win, podium, points (top 10) and not classified use raw frequencies, over all starters.
- **Log loss** uses `(count + 1) / (samples + 2)`.
- **RPS** is over the n + 1 ordered categories, with "not classified" counted as worst.
- **Across races.** Each race weighs the same. The bootstrap resamples whole races (2,000 replicates, percentile 95% limits). Differences between predictors are paired by race.

### D-040 Turning an order into probabilities
- **Date:** 2026-11-12 · **Status:** decided · Refines MATHS.md 17, which said "frequency of each finishing position from each starting rank, smoothed"
- **The model.** Each starter is not classified with probability `q`. The finishers are ordered by `rank + sigma x standard normal`.
- **Walk-forward fit,** on earlier non-holdout races only:
  - `q` is their non-classification rate, with a Beta prior of mean 0.12 worth one race (22 starters).
  - `sigma` minimises the mean RPS of the finishing order among the actual finishers. The grid runs from 0.25 to 8 in steps of 0.25. It is then shrunk toward 3.0 positions with a weight of two races.
  - Round 1 uses the priors alone.
- **Why parametric.** With at most 16 earlier races, a raw table of start rank by finishing position has about 16 observations per cell. One parameter per baseline is stable.
- **The priors** come from general knowledge of pre-2026 seasons. While exploring the data structure in this session, the 2026 non-classification count was printed: 80 of 374 starters. The prior was deliberately left at a pre-2026 level rather than moved toward it.
- **Long-run pace** is a lap-weighted mean over practice stints of at least 6 clean laps on a dry compound, relative to the session's median on the same compound (`estimation/prerace.py`). A starter without a long run is placed at the field median.

### D-041 Backtest records
- **Date:** 2026-11-12 · **Status:** decided · A new stored format; saved experiments are unchanged
- **Layout.** `<data dir>/backtests/<backtest_id>/` holds:
  - `manifest.json`, with its SHA-256 in `manifest.sha256`;
  - `metrics.parquet` (race x predictor x metric);
  - `forecasts.parquet` (race x predictor x driver x category probability);
  - `outcomes.parquet`;
  - `params.parquet` (model v0's resolved parameters per race).
- **Rules.**
  - Written once, never edited, and git-ignored like other derived data.
  - The manifest names the snapshot and its content hash, the code version, the seed, the per-race seeds and parameter hashes, the fitted baseline models and the excluded holdout.
  - Each race's simulations use their own seed, derived from the master seed and the round.
- **Why.** These are full forecasts, not 1,000-race experiments. The first full record is 0.13 MB, where 17 stored experiments would be about 1.2 GB. They are enough for the Stage 8 reliability diagrams.

### D-042 Stage 4 in three parts; telemetry frozen
- **Date:** 2026-11-12 · **Status:** decided; you approved the download
- **The parts:**
  - **4a, race pace from timing data:** lap filters, race fits, the tyre-curve comparison, the lap-number trend, team and driver race pace, calibrated uncertainty, component metrics, and a backtest against v0.
  - **4b, telemetry:** circuit segmentation, segment-type car profiles, the clipping index, and the Ferrari segment gain and loss for one event.
  - **4c:** the energy and active-aero model, and the driver and Ferrari profile tables.
  - Each part ends at a checkpoint.
- **Telemetry download.** You approved it on 2026-11-12 under D-036, for Q and R sessions with one file measured first.
  - **What was fetched:** OpenF1 `car_data` (speed, throttle, brake, rpm and gear), one request per driver per Q and R session of the 17 completed non-holdout races. That is 748 requests, made through the polite fetcher into the raw cache (`f1sim data telemetry`, `data/telemetry.py`).
  - **Measured first:** one qualifying file, 3.5 MB served and 0.17 MB stored, inside the estimate.
  - **Result:** 748 of 748 entries, no failures, 3.56 GB served and 174 MB stored, 28 minutes.
  - **Index:** `raw/freeze/telemetry-*.json`.
  - Holdout races were not downloaded.

### D-043 Representative laps
- **Date:** 2026-11-12 · **Status:** decided · `estimation/laps.py`, MATHS.md 1.3
- **Filters, in order, each counted:**
  1. no time;
  2. in-laps and out-laps;
  3. lap 1 of a race or sprint;
  4. neutralised: overlapping a Safety Car or VSC period, plus 120 s after it ends, or within 600 s of a red flag;
  5. yellow: overlapping a yellow period, by time;
  6. Low Grip Conditions;
  7. not on C1 to C5;
  8. more than 5% above the driver's stint median;
  9. stints with fewer than 5 laps left.
- **Yellow flags** are applied by time because marshal sectors (1 to about 20) cannot be placed on the lap without location data. So the filter removes more laps than strictly needed.
- **Effect on the 17 scored races:** 14,807 of 20,467 race laps are kept (72%). Removed:
  - 2,112 neutralised;
  - 1,486 in-laps and out-laps;
  - 770 yellow;
  - 623 low grip;
  - 334 first laps;
  - 150 in short stints;
  - 106 slow;
  - 77 with no time;
  - 2 not dry.

### D-044 Race fits and model v1
- **Date:** 2026-11-12 · **Status:** decided · `estimation/racepace.py`, `history.py`, `v1.py`, `models/tyre_curves.py`
- **Per-race fit.** Each completed race's representative laps are fitted with:
  - driver effects, with team = the mean of its drivers;
  - compound offsets;
  - a degradation curve per compound;
  - one lap-number trend.
- **Robustness rules.** Each was found while building v1, and each is tested.
  - A driver needs at least 8 representative laps.
  - Compound offsets carry a ridge penalty worth 5 laps. In a sprint nobody stops, so a compound run by one team alone cannot be told apart from that team's pace. Without the penalty, least squares split them arbitrarily (Miami: +19 s compound, +21 s team). A first weight of 50 laps biased identified offsets, which the recovery test caught: planted −0.40 s came back as −0.17 s.
  - A qualifying "best" lap more than 107% of the median counts as no time (Miami: 121.7 s in sprint qualifying).
- **Degradation curves.** Linear, quadratic, cliff at 10, 15, 20 or 25 laps, and exponential at scale 10, 20 or 40.
  - They are compared by leave-one-stint-out cross-validation within each race, pooled over the earlier races, and the simplest within one standard error of the best is chosen. For each predicted race, only earlier races are used.
  - Exploration on all 17 races put `cliff_10` ahead pooled: RMSE 0.816 against 0.836 for linear. But its shape varied from race to race.
  - The engine accepts any curve as a degradation table (`TyreConfig.deg_table_s`). The linear path is unchanged, so the demo hash is unchanged.
- **Pooling by role, not C-number.** Pirelli nominates softer C-numbers for gentler circuits. Pooled by C-number, the estimates said softer compounds degrade less and that the medium was slower than the hard. The role (HARD, MEDIUM, SOFT within an event) is the nomination's own circuit grouping.
- **Pace for race k.**
  - Race k's qualifying gaps to the field median, as fractions, plus each team's and driver's qualifying-to-race correction from earlier races. A correction is the per-race centred mean of (race effect − qualifying gap), shrunk toward 0 by empirical Bayes.
  - Its uncertainty is the spread of this same prediction's errors on the earlier races, each predicted from the races before it (nested walk-forward), with a weak prior.
  - By Hungary (9 earlier races), that is 0.40 s for the team and 0.26 s for the driver, against v0's assumed 0.15 s and 0.10 s.
- **Fuel, reference lap and noise.**
  - The trend sets the fuel effect: time per kg = −trend / burn.
  - The reference lap is the pooled ratio of median race pace to median qualifying lap.
  - Lap noise is per driver, from earlier residuals, shrunk to the field.
- **Strategy.** One common plan: the cheapest clean-air plan for the median car, up to two stops, using two specifications. Plans that differ between cars wait for the Stage 5 rival policies.
- **Weak priors.** `config/model_v1.yaml` holds them. They were set after the exploration printed per-race 2026 trend and slope values, which is why they carry little weight.

### D-045 When a model change is kept; the variants tried
- **Date:** 2026-11-12 · **Status:** decided before the first v1 result
- **Rule.** A change is kept if, on the paired race-level comparison, RPS falls (mean difference below 0) and position error does not rise by more than 0.05.
- **Declared variants.** Exactly these were declared before any of them was run, to limit trying variants until one looks good:
  - **v1b:** v1 without the qualifying-to-race corrections.
  - **v1c:** the sprint-weekend update on top of whichever of v1 and v1b is kept. At a sprint weekend the correction becomes 0.5 x history + 0.5 x the sprint's own race pace minus its sprint-qualifying gap.
  - **v1d** (v1b plus the sprint update) is in the code but was never needed, so it was not run.
- **Every run is reported,** including superseded ones (LOG.md, session 3). The first v1 run had the two data defects above, and its comparison is superseded.
- **Outcome** (final code, backtest `20261112T173419Z-backtest-ddd670c8`; per-race differences, other minus v1):
  - **v1 kept over v0:** RPS +0.011 [0.007, 0.014]; position error +0.05 [0.01, 0.09].
  - **v1b rejected:** RPS +0.000 [−0.001, 0.001]; position error +0.05.
  - **v1c rejected:** RPS +0.008 [0.000, 0.018]; position error +0.24 [0.02, 0.54].
  - **Model v1 as defined in D-044 is the current model.**

### D-046 Component metrics
- **Date:** 2026-11-12 · **Status:** decided · `validation/components.py`, MATHS.md 17
- **Model-agnostic.** A model's point parameters give a RaceConfig. Each representative lap of the race is then predicted with the engine's own clean-air formula, from the lap's actual driver, compound, tyre age and lap number.
- **Reported, in seconds:**
  - lap MAE, RMSE and bias;
  - lap MAE after removing the race's mean error;
  - stint-mean error;
  - team race-pace error, against the after-race fit, both centred;
  - degradation slope error over ages 0 to 15, against the after-race linear fit.
- **Read only after the race.** Race k's laps come through the scoring view, after the race. Strategy and traffic are left to the race-level metrics.

### D-047 Telemetry, circuit segments, profiles and the clipping index (Stage 4b)
- **Date:** 2026-11-13 · **Status:** decided · `data/asof.py` (`telemetry`), `estimation/traces.py`, `segments.py`, `profiles.py`, `explain.py`; MATHS.md 1.4, 2, 5 and 7
- **Read path.** `DataView.telemetry(session_id, driver_id)` reads the frozen OpenF1 car data from the raw cache.
  - It becomes readable exactly when that session's laps do, so the leakage rule is unchanged, and holdout events are refused.
  - It is not a snapshot table: 748 files would add about 16 million rows to every snapshot.
- **Lap traces.** Speed is integrated over time and scaled to the official lap length. Integrated distance runs 0.3% to 1.7% short.
- **A lap is dropped** if:
  - its scale is off by more than 3%;
  - a gap between samples exceeds 2 s (the median lap's largest gap is 1.06 s);
  - more than 40% of its speed values repeat;
  - or it cannot be aligned.
- **Alignment.** Each lap is placed by its speed trace against the median of fast qualifying laps (Pearson correlation of at least 0.90).
  - The search is ±25 s for a driver's first lap, then ±5 s around the previous lap's offset.
  - A wider search would lock onto neighbouring laps, since consecutive laps look alike. A first wide search at Suzuka placed one lap 22.5 s off.
  - In clean sessions the offsets are 0.1 to 0.2 s, at most 1.2 s. Red Bull Ring: a consistent 1.5 s.
- **Stale telemetry.** In the 2026 Hungary race OpenF1 held stale values for every driver from about lap 7: 80% of samples repeated, and 64 of 70 laps affected. Only 97 of 1,229 representative laps are usable, so that race's telemetry is not used.
- **Usable laps, all 17 scored events:**
  - **Qualifying:** 45 to 60 fast laps per event, mostly 100% usable.
  - **Race:** 95 to 100% of representative laps at 12 events. Shanghai 73%, Suzuka 80%, Monza 85%, Hungary 8%.
- **Segmentation** (method version 1; settings in each file):
  - **Reference trace:** the median of the 20 fastest aligned qualifying laps on a 5 m grid.
  - **Corner:** the zone around a real speed minimum, within 10% plus 2 m/s of it and inside its own valley. A minimum is real if it is at most 92% of the top speed of the previous 300 m.
  - **Braking:** brake on in at least half the laps. **Straight:** throttle at least 95%, or a lift above 90% of top speed. **Traction:** partial throttle with speed rising.
  - **Tidying:** pieces under 40 m are split between their neighbours, and segments are cut at the sector ends.
- **How the labelling rules were settled.** Three earlier versions failed, all on Hungary and Mexico City qualifying:
  - "partial throttle, speed falling": 4 corners at Hungary;
  - a corner band without the valley rule: one 515 m "corner" through the Mexico esses;
  - merging into the longer neighbour, which chained corners together.
- **Missing sector lengths.** Where the FIA map gives none (Red Bull Ring), sector ends are the median distance at which fast laps reached their timed sector 1 and 2 times.
- **Circuit files.** `config/circuits/2026/<circuit_id>.yaml` for all 17 scored circuits: 20 to 39 segments, versioned and editable, validated on load. They are small derived data, not raw data, so they are committed.
- **Profiles.** A team's time per segment is the mean over its drivers of each driver's mean over laps. The field reference is the median over teams. Gaps are summed by type and by sector.
- **Bootstrap intervals** (500 resamples of laps within each driver) are given for the type and lap gaps against the three fastest rivals.
- **Clipping index:** (peak speed − speed at the last full-throttle, no-brake point of a main straight) / peak.
  - The first version read speed 5 m before the straight's end. With about 20 m between samples, that mixed in braking and added 1 to 2% of artificial clipping, which a test caught.
  - It is evidence about energy-limited running, not a state-of-charge measurement.
- **The event explained** was chosen by data quality, not by Ferrari's result: the most recent dry non-holdout race with clean qualifying and race telemetry. That is Mexico City (round 19). Interlagos was wet, and Hungary's race telemetry is stale.
  - Report: `docs/reports/2026-19-rodriguez-ferrari-segments.md`.
- **Not built yet:**
  - pooling segment-type profiles across events, and feeding them into the lap-time model (a model change for the backtest);
  - overtaking and Straight Mode zones;
  - intervals for single segments and speeds.

### D-048 Energy model in the engine; experiment schema 2
- **Date:** 2026-11-13 · **Status:** decided; you chose schema 2 and inert defaults · `models/race.py` (`EnergyConfig`, `CarPlan.energy_modes`), `engine/race.py`, `engine/integrity.py` (check 8), `config/energy_model.yaml`, `config/energy.py`; MATHS.md 5
- **State of charge.**
  - It is tracked per car per lap inside the window (EN-05, 4 MJ), starting at 2 MJ (assumed).
  - Each stint has an energy mode. Save stores 0.5 MJ per lap and costs 0.15 s; attack spends 0.5 MJ and gains 0.15 s; neutral does nothing. Both magnitudes are assumed, at 0.3 s per MJ.
  - A mode that would leave the window is run as neutral for that lap.
  - Recharge per lap is the limit (EN-06 base, 8.5 MJ) minus the save amount, plus what a save stores, so it never exceeds the limit. EN-07's lower designated limit applies to unnamed events and is not used (R-07).
- **Overtake.** A car starting a lap, from lap 2 on, less than the detection gap (1 s, A-04) behind the car ahead on the road has it for that lap. It raises the Recharge allowance by 0.5 MJ (EN-09) and adds `overtake.pass_bonus` to the pass probability.
- **Inert by default, your decision.** Every car runs neutral unless a strategy gives it a mode (Stage 6), and `pass_bonus` is 0 until calibrated on 2026 passes at the detection gap (Stage 5).
  - With these defaults race outcomes are exactly those of the engine without energy. The neutral term is an exact 0.0, and the bonus is applied only when above 0.
  - Proof:
    - the demo's per-car mean positions over the 20-race regression run are identical;
    - the v0 and v1 backtest rows (seed 20261112, 17 races) are identical to MODEL_PERFORMANCE.md;
    - a test compares lap times and events with and without energy.
- **Integrity check 8** now checks:
  - fuel never rises;
  - state of charge stays in its window and moves by exactly the mode run;
  - Recharge never exceeds the limit plus the Overtake allowance.

  It is tested on every lap of 200 races with random modes and settings (TESTING.md 4).
- **Experiment schema 2, your approval.**
  - The laps table gains `soc_mj`, `energy_mode` and `overtake`; the attribution table gains `energy`.
  - A schema 1 experiment still reads, with those columns as missing, never 0.
- **Regression reference regenerated** for this reason (D-032's rule): the result hash covers the new arrays, the parameter set gained the energy settings, and `MODEL_VERSION` is now `stage4c-energy`. The mean positions are unchanged.
- **Not modelled:**
  - energy per segment;
  - Boost Mode;
  - per-event Recharge limits;
  - the Straight Mode and Corner Mode zones. Active aero in normal grip is inside the measured pace (MATHS.md 5).

### D-049 Driver traits and the team profile
- **Date:** 2026-11-13 · **Status:** decided · `estimation/season_profiles.py`; MATHS.md 6 and 7
- **Driver traits,** from the 17 completed non-holdout races, each with its sample size:
  - race pace within the team (shrunk by empirical Bayes);
  - qualifying gap to the teammate, in the last segment both reached;
  - consistency (median robust residual spread);
  - tyre wear multiplier against the field;
  - start gains against the average from the same grid slot;
  - retirements and non-starts.
- **The wear multiplier is measured within each stint** (centred tyre age and residual). The first version let the driver's own effect absorb part of the slope, so a planted 0.7 read 0.91; the recovery test caught it.
- **Not estimated:**
  - wet pace (too few wet races);
  - overtaking and defending (Stage 5);
  - pressure (MATHS.md 6);
  - retirement causes (Jolpica gives only "Retired").
- **Team profile:**
  - segment-type gaps to the field per event and pooled, in qualifying and race, with bootstrap intervals over events;
  - top speed and clipping on each event's longest straight;
  - wear multiplier;
  - qualifying-to-race conversion;
  - stationary pit times;
  - retirements.
- **Commands:** `f1sim profiles drivers` and `f1sim profiles team <team>`. Reports are in `docs/reports/`.
- **Clipping time loss.** The time lost after the peak against holding the peak speed, (1/v − 1/v_peak) summed over 5 m steps, is added to the clipping index as a lap-time cost of energy-limited running (`profiles.clipping`, `time_loss_s`).

### D-050 Stage 5 split; incidents and neutralisations; model v2; experiment schema 3
- **Date:** 2026-11-15 · **Status:** decided; you approved schema 3 ("yes to both") · `models/race.py` (`IncidentConfig`), `engine/race.py`, `engine/integrity.py` (checks 3 to 5, 7, 9 and new 11), `estimation/incidents.py`, `estimation/v2.py`, `config/model_v2.yaml`, `experiments/assemble.py`; MATHS.md 9, 11 and 12
- **Stage 5 is split,** as Stages 2 and 4 were:
  - **5a:** non-starts, retirements, Safety Car, VSC and red flag; model v2.
  - **5b:** overtaking calibration (including Overtake at the detection gap), pit-lane loss per circuit, stationary-time distributions, double stacks.
  - **5c:** strategy policies (including reacting to a Safety Car), weather, scenario profiles.
- **Engine.**
  - **Non-starts and retirements.**
    - A car may fail to start. On lap 1, and on each later lap, it may retire.
    - The draws come from the car's own uniform stream (purpose RELIABILITY).
    - A retiring car does not complete that lap. It is classified if it covered the required share of the winner's laps.
  - **Triggered neutralisations.** A retirement brings out a Safety Car, a VSC or a red flag with set probabilities, from the next lap. The duration is drawn from a list (purpose INCIDENT).
  - **Independent neutralisations.**
    - Each kind has a Poisson count per race, on uniformly drawn laps (purpose SAFETY_CAR).
    - Where periods overlap, the stronger status wins: red flag over Safety Car, Safety Car over VSC.
  - **Safety Car lap.**
    - The first car laps at `sc_ratio` x the field's median clean lap.
    - The others lap at `sc_catchup_ratio` x their own clean lap, until they are `sc_queue_gap_s` behind the car ahead.
    - There is no passing.
  - **VSC lap.** Every car laps at `vsc_ratio` x the field's median clean lap, so gaps are held.
  - **Red-flag lap.**
    - It is run as a Safety Car lap. The cars on the lead lap are then re-spaced `restart_gap_s` apart.
    - A car a lap or more down keeps its time, so it stays laps down.
    - The first version re-spaced those cars too, which un-lapped them; the backtest's integrity checks caught it.
  - **Pit stops** under either cost (ratio − 1) x `pit_bypass_s` less (MATHS.md 9).
  - **Overtake** is off under a Safety Car or red flag, and on the lap after one.
  - **A car that has taken the flag cannot retire.**
    - When a lapped car draws a failure after the flag, the engine re-runs the race with the flag time known. It already did this for passes after the flag.
    - The re-run repeats until nothing changes, at most three times (made true in every case by D-061). This is needed because removing a retirement can remove the neutralisation it brought out.
  - **Attribution** gains a `neutralisation` component: the extra time on neutralised laps, and the gap gained at a red-flag restart.
  - **With no incidents, the engine is exactly the Stage 4c engine.** Proof:
    - 40 demo races (54,528 laps) give identical lap times, crossing times, positions and statuses to the committed 4c code;
    - the regression run's mean positions are unchanged;
    - the v1 and baseline rows of the backtest below are identical to MODEL_PERFORMANCE.md.
- **Integrity.**
  - Checks 3, 4, 5, 7 and 9 now allow cars that stopped: a non-starter has 0 laps, a car with no lap has no total time, and check 4 is not applicable when every car stopped.
  - **New check 11:** under a Safety Car or VSC, among cars that neither pitted nor stopped, the order at the line is the order on the lap before.
- **Experiment schema 3, your approval.**
  - The attribution table gains `neutralisation`. Schema 1 and 2 experiments still read, with it as missing, never 0.
  - `MODEL_VERSION` is now `stage5a-incidents`. The regression reference was regenerated (D-032's rule), because the result hash covers the new component; the mean positions are unchanged.
- **Model v2** is model v1, unchanged, plus incident parameters. They are estimated walk-forward from the earlier non-holdout 2026 races, read through race k's own view (`estimation/incidents.py`):
  - **Retirement hazard per lap after lap 1, by team.**
    - Retirements over car-laps, shrunk toward the field rate (gamma-Poisson, 600 car-laps of weight).
    - The field rate is itself shrunk toward 0.0025, with 2,000 car-laps of weight.
    - The gamma sd is drawn per simulation, and the drawn value is clipped to [0, 1].
  - **Lap-1 hazard and non-start probability:** field-wide, each with a beta prior (0.02, weight 22 starts).
  - **P(kind | retirement):** periods deployed within one lap of a retirement, over retirements (A-10), with beta priors.
  - **Other periods per race,** with gamma priors.
  - **Circuit factor,** from the 2023–2025 history (D-051).
    - It is (events at the circuit + 3 x the all-circuit rate) / ((past races + 3) x the all-circuit rate).
    - It scales both the probabilities and the rates.
    - Madrid and Sepang have no history, so they get 1.
  - **Durations** come from the earlier races' periods, once there are three of a kind.
    - A period ends at its own end message, or at the next deployment of any kind, a red flag included.
    - The first version paired a Safety Car that a red flag interrupted (Mexico City, lap 44) with a later Safety Car's end message, which gave 19 laps.
  - **Lap-time ratios:** the median clean lap in each period over the race's median clean lap.
    - A VSC uses the time between its messages.
    - A Safety Car uses its whole laps, by lap number. Its "in this lap" message comes at the start of a lap that is also slow.
  - **Assumed** (`model_v2.yaml`): catch-up ratio 1.20, queue gap 1.0 s, restart gap 0.25 s, pit bypass 25 s.
  - **The priors are weak** because they were set after the Stage 5 exploration had printed 2026 season totals (LOG.md, session 4).
  - **The strategy is still v1's fixed plan.** A car does not react to a Safety Car; a planned stop that happens to fall under one is just cheaper. Reacting comes in 5c.
- **The 2026 facts behind it** (17 completed non-holdout races):
  - **Retirements:** 72 in 366 starts, 2 of them on lap 1. That is 0.00335 per car-lap after lap 1. Non-starts: 2.1%.
  - **By team, after shrinkage:** Aston Martin 0.0104 per lap (about 45% of races at 57 laps); Mercedes 0.0019.
  - **Neutralisations:** 14 Safety Cars, 20 VSCs and 4 red flags. Within one lap of a retirement came 11 of the Safety Cars, 9 VSCs and 2 red flags.
  - **Lap-time ratios:** 1.39 under a Safety Car, 1.33 under a VSC.
- **Declared variants (D-045), before any result:**
  - **v2b:** retirements and non-starts only, with no neutralisations.
  - **v2c:** every team gets the field hazard.
- **Outcome** (backtest `20261115T162916Z-backtest-bd64e91c`; per-race differences, other minus v2):
  - **v2 kept over v1:**
    - RPS +0.019 [0.007, 0.031];
    - position error −0.00 [−0.03, 0.02];
    - not-classified Brier +0.044 [0.029, 0.059].

    v1 is better on win Brier, by 0.002 [0.001, 0.003].
  - **v2c rejected:** RPS +0.004 [0.001, 0.007]. Team hazards help.
  - **v2b:** RPS +0.00007 (9 races to 8); position error +0.01 [−0.01, 0.03].
    - Under the rule, neutralisations are kept. They are kept because the rule decides so, not because they improve anything measurable yet.
    - With one common fixed plan, they move finishing order very little. Stage 5c, where cars pit under a Safety Car, is where they should matter.
  - **Model v2 as defined here is the current model.**

### D-051 OpenF1 2023–2025 race history: download and use
- **Date:** 2026-11-15 · **Status:** decided; you approved the download ("yes to both") · `data/history.py`, `f1sim data history`
- **What was downloaded.**
  - For each Grand Prix race of 2023, 2024 and 2025 (70 races; no sprints or testing): OpenF1 `race_control` and `pit`.
  - Each season's `meetings` and `sessions` calendar.
  - It used the same source, client, cache and polite rate as the 2026 freeze (D-036). Raw files stay local and git-ignored; the index is `raw/freeze/history-*.json`.
- **Use in 5a:** only the circuit factor for neutralisations (D-050).
  - The counts are deployment messages: 0.66 Safety Cars, 0.46 VSCs and 0.16 red flags per race.
  - A 2026 event is matched to its circuit through `circuit_key` in the 2026 OpenF1 calendar.
- **Not used for:** retirement rates, pace, or anything else specific to 2026, because the 2026 cars and power units are new.
- **The `pit` files** are for Stage 5b pit-lane losses; pit-lane geometry carries over between seasons (MATHS.md 9).
- **No leakage:** all of it predates the 2026 season.


### D-052 Pit stops and overtaking calibration; model v3
- **Date:** 2026-11-16 · **Status:** decided · `models/race.py` (`PitConfig`), `engine/race.py`, `experiments/assemble.py`, `experiments/runner.py` (`map_simulations`), `estimation/pits.py`, `estimation/overtaking.py`, `estimation/v3.py`, `config/model_v3.yaml`; MATHS.md 8 and 9
- **Engine.**
  - **Stationary time** of a stop is the team median x exp(sd x z), plus, with probability q, a delay drawn uniformly from a list. The draws come from the car's PIT_STOP stream, drawn only when the spread or the delay is above 0.
  - **Double stacks.** With `queue_buffer_s` set, a team's second car in on the same lap waits until the first has left plus the buffer. Arrival order and spacing are taken from the gap at the line at the start of the lap. The wait is part of the stop's stationary time, so no new attribution column and no change to the stored format.
  - **The defaults are the fixed stationary time of Stage 1.** The demo's results are unchanged (the regression hash is the same).
- **Data facts behind it** (17 non-holdout races; set the weak priors):
  - **Stationary times.** 402 green-flag stops have one. The body (4 s or under, 307 stops) has a median of 2.8 s and a log sd of 0.16. Team medians run 2.5–3.3 s.
  - **Delays.** 95 stops are over 4 s and 50 over 6 s, up to 27 s; the lane times rise with them. Served penalties cannot be told apart: race control's penalty messages carry no driver.
  - **Unplanned stops.** Stops on laps 1–3 are mostly repairs after lap-1 damage. The engine has no unplanned stops, so they are left out.
  - **Lane times.** The 2023–2025 OpenF1 lane times (2,339 stops) match 2026 at most circuits within about 1 s.
  - **Lap-based lane loss** is about 3 s below the lane time, on the median.
  - **Teammates in on the same lap** under green: 37 times, mostly 6–50 s apart, so they rarely queued. Under a Safety Car: 29.
- **Overtaking data** (U-09):
  - The 2026 pass rate falls steeply with the gap at the line: 41% under 0.4 s, 16% at 0.4–0.6 s, 6% at 0.6–0.8 s, about 2% from 0.9 to 1.4 s.
  - There is no jump at the 1 s detection gap: 1.5% just under it against 2.9% just over, and no clean step with pace advantage held level.
  - **So the effect of Overtake cannot be separated from the effect of the gap with line timing.** `overtake.pass_bonus` stays 0, and the calibrated pass chance absorbs Overtake.
  - The user's circuit priors rank the 2026 circuits' pass rates only loosely (Spearman 0.48).
- **Model v3** = model v2 plus, walk-forward from the earlier non-holdout races:
  - **Lane loss per circuit:** the circuit's median 2023–2025 lane time minus a bypass offset. The offset is the median over earlier 2026 races of (lane time − lap-based lane loss), with a prior of 3 s at a weight of 2 races. Madrid and Sepang have no history, so they use the earlier races' median lap-based loss. **The common plan is chosen with this lane loss.**
  - **Stationary times:** team medians shrunk toward the field (10 stops of weight); a pooled log sd; a delay probability (beta prior); delay sizes from the earlier excesses. Green-flag stops after lap 3 only.
  - **Double-stack queue,** with an assumed buffer of 1.0 s.
  - **Overtaking scale.** p_max = min(1, s x the user's circuit prior). Each earlier race is simulated at seven scales (0.25 to 3) with model v2's inputs from its own race-start view, 100 simulations per scale on common seeds. s minimises the squared log difference between simulated and real pass counts, with a prior at s = 1 of weight 2 races. Passes are counted the same way in both: order swaps at the line between consecutive green laps, from lap 2, with neither car pitting.
- **Declared variants (D-045), before any result:**
  - **v3b:** v3 without the overtaking calibration.
  - **v3c:** v3 without the stationary-time distribution and the queue.
- **Before the backtest, the calibration check showed** that with the user's priors the engine makes too few passes: Albert Park 21 against 58 real, Suzuka 22 against 40, Monza 71 against 102; Monaco matched, at 14. Even with p_max capped at 1, Albert Park reaches only 42, because the pass chance also depends on pace advantage through the logistic.
- **Outcome** (backtest `20261116T104856Z-backtest-2d0bf35d`; per-race differences, other minus v3):
  - **v3 is not kept.** RPS does not fall: v2 minus v3 is −0.00006 (v3 better in 8 races, worse in 9), with position error +0.01 [−0.03, 0.05]. It is better on points log loss (+0.005 [0.002, 0.010]), but the rule is RPS.
  - **v3b:** RPS +0.00003 against v3 (8 races to 8). **v3c:** −0.00001 (7 to 10). Neither beats v2.
  - **Model v2 stays the current model.** The engine keeps the stationary-time distribution and the queue, which are off unless given, because Stage 5c's strategy policies need them.
- **What the null result shows:**
  - Order and probabilities barely depend on these parts while every car runs one fixed plan.
  - With p_max capped at 1, the scale settled at 1.2 to 1.6, more passes than with the user's priors. But one scale cannot serve Monaco and the high-passing circuits together.
  - The engine ties a pass to the pace advantage, while the 2026 data say the gap at the line matters most (R-25).


### D-053 Stage 5c split; strategy policies and plans that differ between cars; model v4
- **Date:** 2026-11-16 · **Status:** decided · `models/race.py` (`PolicyConfig`), `engine/race.py`, `engine/integrity.py` (check 7), `experiments/assemble.py`, `estimation/strategy.py`, `estimation/v4.py`, `config/model_v4.yaml`; MATHS.md 14
- **The rest of Stage 5 is split** like the stages before:
  - **5c:** strategy policies and plans that differ between cars.
  - **5d:** weather and scenario profiles.

  Weather can hardly be backtested: the data hold no pre-race forecast, and observed weather would leak.
- **Engine: a policy, the same for every car,** evaluated once per lap before the pit entry. The rules, in order:
  1. a planned stop that is due;
  2. under a Safety Car, the next planned stop once the stint is at least `sc_min_stint_laps` old;
  3. under a VSC, the next planned stop if it is due within `vsc_window_laps`;
  4. under a late Safety Car, with no stop left and old tyres, a stop for `late_compound`;
  5. at a red flag, a free change to the next planned set (using that stop up), or to a fresh set (B5.14.4). It has no lane or stationary time and records a `TYRE_CHANGE` event.
  - After an early stop, later planned stops move so that each stint keeps the minimum length, never past the second-last lap. No rule fires on the last lap.
  - **Team orders:** with `hold_position`, teammates never pass on track. A shared pit stop can still swap them.
  - **With no policy, the engine follows the plans exactly,** as before. The demo's result hash is unchanged.
- **Integrity check 7** allows a policy's stops at other laps, the late compound, and a red-flag reset; without a policy it is as strict as before.
- **Plans that differ between cars.** Each car draws its plan per simulation from a menu (`strategy.menu`, `strategy.menu_weight`), on its own RIVAL_POLICY stream, so one car's draw never changes another's. The primary team's cars draw too; fixing them to a chosen strategy is Stage 6.
- **Model v4** = model v2 plus:
  - **Contingency rules,** with assumed values: Safety Car minimum stint 8 laps, VSC window 5 laps, late stop for softs with up to 15 laps left on tyres at least 10 laps old, red-flag change on.
  - **The plan menu.**
    - The base plan is the model's cheapest clean-air plan. Its stop laps are spread by the real spread of 2026 first green-flag stops around each race's median, as a fraction of race distance: a robust sd, with a prior of 0.08 at a weight of 20 stops.
    - The alternative is the cheapest plan with the other number of stops. It carries the share of real full-distance cars whose number of green-flag stops differed from the race's most common count, with a prior of 0.2 at a weight of 20 cars.
- **The first menu design was replaced before any result was seen.**
  - It drew plans with P ∝ exp(−cost / T), with T the maximum-likelihood fit to the real plans' regret under the model's own clean-air costs.
  - On the mechanism check (Mexico City, 15 earlier races, 52 real plans), the real plans sat 15–44 s from the model's best plan, Marina Bay excepted at 1.7 s. That is further than the average legal plan, so T ran to its upper bound of 2,000 s and the draw was nearly uniform.
  - **The model's clean-air tyre costs do not rank plans the way teams do (R-26).**
- **Declared variants (D-045), before any result:**
  - **v4b:** v4 without the plan menu (every car on v2's common plan, with the contingency rules).
  - **v4c:** v4 without the contingency rules (drawn plans followed exactly).
- **Mechanism check, before the backtest** (Mexico City, 200 simulations):
  - **Fitted values:** stop-lap spread 0.053 of race distance (155 real first stops); other stop count 0.32 (228 cars).
  - **Simulated first stops** spread by a standard deviation of 9.3 laps; the real per-race values run from 0.8 to 16 laps.
  - **Pitting in the first laps of a neutralisation:** 53% under a Safety Car (real 54%) and 10% under a VSC (real 14%). Nothing was tuned to these figures.
- **Outcome** (backtest `20261116T122719Z-backtest-b3a8d631`; per-race differences, other minus v4):
  - **v4 is not kept.** RPS does not fall: v2 minus v4 is −0.00009 (v4 better in 6 races, worse in 11). Position error is 0.01 worse [−0.04, 0.01].
  - v4 is better on points log loss (+0.005 [0.002, 0.009]) but worse on win Brier, podium Brier and podium log loss.
  - **v4b:** RPS −0.00008 against v4 (6 races to 11); it does not beat v2 either (+0.00001). **v4c:** +0.00005 (9 to 8).
  - **Model v2 stays the current model.** The engine keeps the policy layer, which is off unless given. Stage 6's strategy work and the Ferrari strategy questions need it.
- **What the null result shows:**
  - Plan variety is centred on the model's best plan, which is one stop finishing on softs at every one of the 17 races (for example MEDIUM to SOFT on lap 28). Real teams mostly ran MEDIUM to HARD.
  - Varying the stop lap around the wrong plan spreads the probabilities without making them better.
  - The contingency rules reproduce the share of cars that pit under a Safety Car, but they cannot move the forecast while the plans themselves are off (R-26).

### D-054 Tyre costs from the plans teams chose (R-26); model v5
- **Date:** 2026-11-16 · **Status:** decided; you chose v5b at the checkpoint (2026-11-17) · `estimation/tyre_choice.py`, `estimation/v5.py`, `config/model_v5.yaml`, `validation/plans.py` (`f1sim validate plans`); MATHS.md 14
- **Why.** You said "yes commit, then fix the tyre costs". The lap-time fits pool soft stints mostly from gentle circuits and hard stints mostly from severe ones. By the end of the season they gave the soft the lowest wear of the three (0.033 s per lap against 0.063 for the hard), so the cheapest plan finished on softs at all 17 races (R-26).
- **What is fitted.** The tyre costs, fitted walk-forward to the real plans of the earlier races by maximum a posteriori (MATHS.md 14). The cost of a plan has five parts:
  - compound offsets and linear wear, kept in compound order;
  - a value per stop of track position (the stop premium);
  - a preference for the starting compound;
  - a choice temperature;
  - wear severity that varies between races, so that one set of costs gives both one-stop and two-stop races.

  The tyre values' priors are centred on the lap-time fit's. The stop loss uses the race's pit-lane time; a neutralised stop is cheaper, as the engine has it. A red flag is a free change.
- **Which plans count:** stop laps from the pit table, compound order from the stints, because OpenF1's stint boundaries are wrong at some races. Red-flag suspensions are recognised (pit-lane entries of 1,800 s), and an early red flag restarts the plan. Over the 17 scored races, 121 plans from 12 races count.
- **Model v5** = model v2, with three changes:
  - the lane loss is the circuit's 2023–2025 pit-lane time minus the pooled offset;
  - the common plan is the cheapest under the fitted costs;
  - in the engine, the fitted tyre values replace v2's.
- **Declared variants (D-045), before any result:**
  - **v5b:** the engine keeps v2's lap-time tyre values; the fitted costs only choose the plan.
  - **v5c:** v5 with each car drawing its plan from the fitted choice model, and model v4's contingency rules.
  - **Keep rule:** each variant against v2 under D-045; if more than one passes, the one with the lowest RPS.
- **Changed during the mechanism check, before any backtest result:**
  - **The stop premium was added.** Without it the wear came out near zero (hard 0.005 s per lap). Teams rarely add a stop, and with a stop costing only its pit loss, only near-zero wear explains that.
  - **The order constraints were added.** With few races, the fit gave the hard a negative wear (Suzuka), and the medium and soft offsets slower than the hard (Hungaroring).
  - **The lane-time offset is pooled as model v3 pools it.** Over two races, the median of all stops was 8.8 s.
- **Already seen while designing (so not confirmatory):** the walk-forward plan scores. Real plans have a log-likelihood per car of −8.76 under the fitted costs, against −10.08 under the lap-time costs and −9.80 for a uniform choice. That is +1.32 [−0.03, +2.83] per race over 10 races.
- **Outcome** (backtest `20261116T203518Z-backtest-1b217485`, reproducing `20261116T171319Z-backtest-1b217485`; other minus v5):
  - **v5 passes the rule:** v2 minus v5 RPS +0.000011 (v5 better in 11 races, worse in 5); position error 0.007 better.
  - **v5b passes too:** v2 minus v5b RPS +0.000009; the same position error as v5.
  - **v5c fails:** v2 minus v5c RPS −0.000204 (better in 7, worse in 10), and position error 0.012 worse.
  - **The declared tie-break would keep v5: its RPS is lower than v5b's by 0.000001.** v5 and v5b give the same finishing positions in every race.
  - **You chose v5b** ("commit, then v5b", 2026-11-17), overriding the tie-break. It forecasts the same as v5 and keeps v2's lap-time accuracy. **Model v5b is the current model.** The fitted costs choose its plan; the engine keeps v2's lap-time tyre values.
  - **v5's engine tyre values predict lap times worse than v2's.** The debiased lap error is 0.887 s against 0.809 (−0.078 [−0.128, −0.029]), and the degradation-slope error is 0.054 against 0.031. v5b keeps v2's lap-time accuracy.
  - All the forecast differences are far inside their intervals. **The fix is for strategy, not the forecast:** the common plan is now MEDIUM to HARD at 15 of 17 races (MEDIUM to SOFT at the first two, which have no or one race of history).
- **What it shows (R-26, R-27):**
  - **The plans are fixed; the tyre physics are not settled.** Within a race, lap times show the soft wearing about as fast as the hard, while the plans say it wears about 2.5 times as fast.
  - Teams also act as if each stop costs about 33 s beyond the pit loss, through track position.
  - The two sources disagree. Which one the engine should carry matters for Stage 6, where strategies are scored in the engine.

### D-055 Stage 5d: weather, the pre-start notices, scenario profiles; model v6
- **Date:** 2026-11-17 · **Status:** decided · `models/race.py` (`WeatherConfig`), `engine/race.py`, `engine/integrity.py` (checks 7 and 9), `experiments/assemble.py`, `estimation/weather.py`, `estimation/v6.py`, `config/model_v6.yaml`, `experiments/scenarios.py`, `config/scenarios/`; MATHS.md 13
- You said "yes commit, then continue": the v5b record update was committed as `b0bb77f`.
- **Weather in the engine** (MATHS.md 13):
  - a rain chain with persistence, and track wetness that rises in rain and falls as the track dries;
  - three tyre families, each with a linear wet-track penalty; the crossovers are where they meet;
  - each car switches family by its own margin; planned stops wait while it is on intermediates or wets;
  - Low Grip Conditions switch Overtake off; retirements are more likely in the wet;
  - a red flag is a free change to the right family.

  With `weather` None the engine is unchanged; the regression hash is unchanged. `MODEL_VERSION` is `stage5d-weather`.
- **A rules fix found on the way:** the two-dry-specification rule (B6.3.6) no longer binds a car that used intermediates or wets. Before, such a car would have been disqualified. No earlier race had wet tyres, so no earlier result changes.
- **The stored format is unchanged.** The wet-track penalty is part of the `tyre_compound` component. Rain and Low Grip are events (`RAIN_START`, `RAIN_END`, `LOW_GRIP_ON`, `LOW_GRIP_OFF`), and wetness is in the in-memory result only. A separate `weather` attribution column would be a schema change, which needs your approval; it is offered at the checkpoint.
- **Weather can be partly backtested after all.** D-053 expected otherwise, but race control's notices before the start, which P-007 lets a backtest read, carry two things:
  - **the FIA's rain risk** ("RISK OF RAIN FOR THE F1 RACE IS X%"), at 16 of the 17 scored races;
  - **Low Grip Conditions** declared before the start (Sepang, Interlagos, and Zandvoort, withdrawn before the start).
- **Model v6** = model v5b, the current model, plus weather from those notices:
  - a wet start after a Low Grip notice;
  - rain during the race from the risk × a scale fitted walk-forward to how often earlier races had tyre-changing rain;
  - assumed penalties, wetness dynamics and margins, set after the exploration of the wet races.
- **Declared variants (D-045), before any result:**
  - **v6b:** no rain during the race (only the start condition).
  - **v6c:** the risk at face value (scale 1).
  - **Keep rule:** each against v5b; if more than one passes, the one with the lowest RPS.
- **Scenario profiles** (brief 10.4): clean, normal, high_risk and your own files, applied as labelled overrides with `--scenario`. high_risk rests on the 90th-percentile race:
  - retirement hazards × 1.65 (2026 retirements per race: mean 4.24, 90th percentile 7);
  - independent neutralisation rates × 2.05 (2023–2026 periods per race: mean 1.46, 90th percentile 3);
  - rain × 2 (the FIA risk at face value).
- **Outcome** (backtest `20261117T130440Z-backtest-94ec9b51`, reproducing `20261117T125704Z-backtest-94ec9b51`; minus v5b):
  - **v6 is not kept.** Its RPS is 0.000167 worse than v5b's (better in 2 races, worse in 6, the same in 9). Position error is 0.007 better (Red Bull Ring).
  - **v6b:** RPS +0.000040 (1 race better, 1 worse). **v6c:** +0.000293. Neither is kept, and **model v5b stays the current model.**
  - **Interlagos,** the one race with rain during it, is better under all three (v6 −0.0012).
  - **Sepang** is worse under all three (v6 +0.0027, v6c +0.0051). The Low Grip notice led the model to a wet start, but the track was only damp: 9 cars started on intermediates, and most of the field ran on slicks.
  - **Miami (40%), Hungaroring (20%), Zandvoort (30%) and the Red Bull Ring (10%)** had a rain risk and no rain; v6 is slightly worse at each.
  - **By Interlagos the scale is 0.53.** No earlier race had tyre-changing rain, while the risks summed to 2.45.
- **What it shows:**
  - **A rain risk spreads the forecast without sharpening it.** It pays only at the rare races where rain comes. With one such race among 17, the backtest cannot reward it.
  - **A Low Grip notice before the start does not tell a damp track from a wet one** (R-18).
  - The engine keeps the weather, which is off unless given. Stage 6's strategy questions in the rain need it, and so do the scenarios.

### D-056 Stage 6 split; manual strategies and their comparison on common random numbers (Stage 6a)
- **Date:** 2026-11-18 · **Status:** decided · `strategy/files.py`, `strategy/evaluate.py`, `strategy/report.py`, `cli/strategy_commands.py`, `estimation/models.py`; `models/race.py` (`RaceConfig.car_policies`), `engine/race.py`, `engine/integrity.py`, `experiments/assemble.py`; MATHS.md 16
- You said "commit and continue": Stage 5d was committed as `e9df827`.
- **Stage 6 is split** like Stage 5:
  - **6a:** real races as inputs, manual strategies, and their comparison on common random numbers.
  - **6b:** the optimiser (staged evaluation, successive halving, refinement, joint mode), the Pareto front, screening-run storage, and the manual-versus-optimised report, with the R-27 check under both sets of tyre costs.
- **Real races as inputs.** The model dispatch of the backtest moved into `estimation.models.ModelBuilder`, and the backtest now uses it.
  - It builds any model for a completed, non-holdout race from that race's race-start view, exactly as the backtest does.
  - Three races rerun at the same seed gave the stored per-race results.
  - Holdout races are refused (`LeakageError`), as in the backtest. `CURRENT_MODEL` is `v5b`.
- **Manual strategies** are a YAML file (brief 11.1):
  - **Per car:** stints, as `MEDIUM@28,HARD` or a list; a start tyre age; energy modes per stint; contingency rules.
  - **Pace mode and fuel management** are accepted and flagged as not modelled.
  - **Validation** against the race and regulations: cars, compounds, stop laps, TYR-05 (exempt with wet tyres), energy modes, contingency fields, and tyre sets when you have imported them. An invalid strategy raises `StrategyValidationError` (exit 8).
  - **Commands:** `f1sim strategy create/show/validate`.
- **How a strategy reaches the engine,** with no change to the stored format:
  - **The plan** goes into the template.
  - **Contingency rules and energy modes** become override parameters, each naming the strategy file and its SHA-256: `policy.car.<car_id>.*` (the engine's new per-car policies, `RaceConfig.car_policies`) and `strategy.energy_modes.<car_id>`.
  - **`strategy.fixed.<car_id>`** keeps the plan even when the other cars draw from a plan menu. This is what 5c noted Stage 6 must do for the Ferrari cars.
  - **With no per-car policy** the engine is unchanged; the regression hash is unchanged.
- **The comparison** (`f1sim compare`): every strategy runs on the same master seed, so on the same random numbers. It reports four things, as specified in the brief's section 11.3:
  - **each objective** for each Ferrari car and the team;
  - **the paired difference** from the reference (the model's own plan by default), simulation by simulation, with an interval and whether it excludes 0;
  - **the variance reduction** that common random numbers achieve, measured: (var A + var B) / var(A − B) on team points;
  - **why:** time in the pit lane, on tyres, in traffic and under neutralisations; stops; and the points difference in races with and without a neutralisation.
- **Example** (Mexico City, 1,000 simulations, seed 20261118; `docs/reports/2026-19-rodriguez-strategy-comparison.md`):
  - **one-stop-early** (MEDIUM to lap 22): −4.48 team points [−4.85, −4.12].
  - **two-stop:** −0.17 [−0.63, +0.28], not distinguishable.
  - **soft-finish** (MEDIUM to lap 42, then SOFT): **+3.04 [+2.55, +3.52]**.
  - **Variance reduction:** 4.7–8.0×.
  - **Reproducibility:** the same report with 2 workers as with 4.
- **What the example shows (R-27):** under the current model's tyre values, finishing on softs is the best of the four. This is the plan the lap-time fits favour and teams avoid. The optimiser in 6b would therefore recommend it, so 6b scores strategies under both sets of tyre costs before anything is recommended.

### D-057 The strategy optimiser, the race it scores in, and screening storage (Stage 6b)
- **Date:** 2026-12-23 · **Status:** decided; you approved the storage format the same day (built in D-058) · `strategy/environment.py`, `strategy/pool.py`, `strategy/optimiser.py`, `config/optimiser.yaml`, `strategy/report.py`, `cli/strategy_commands.py`; `estimation/models.py`, `engine/race.py`, `experiments/assemble.py`; MATHS.md 16
- You asked for 6a to be committed (`b2e921e`), and later said "lets carry on".
- **The race a strategy is scored in is not the forecast model as it stands.** In model v5b every rival stops on the same lap and none reacts to a Safety Car. For strategy work each rival draws its plan from the plan-choice model (D-054) and runs v4's contingency rules (D-053), and a team's second car queues when both stop on one lap (D-052). The Ferrari reference is the model's common plan with the same rules.
  - `f1sim compare` now uses this race too, so manual and optimised strategies are judged alike. `--model v5b` still runs 6a's version.
- **Both sets of tyre costs are searched and reported** (R-27).
- **The search** (`f1sim optimise`; settings in `config/optimiser.yaml`):
  - 552 coarse plans per car, 16 simulations each on common random numbers, doubling to 256;
  - a plan is dropped only when distinguishably worse than the best at 99%, and no better on points, wins or podiums; a budget cut is counted and reported;
  - then stop laps, contingency rules, the best at each stop count, and pairs for the two cars.
- **The final evaluation uses new random numbers.** MATHS.md 16 had planned the same seeds; that would report the luck a plan was picked for.
- **Checked against an exhaustive screen** at Mexico City. The 12 best of all 552 plans for Leclerc, on a different seed, were run against the plan the search found, 800 simulations on a third seed. None was better under either set of costs; 10 and 12 of the 12 were distinguishably worse.
- **Example** (Mexico City, 1,000 simulations per finalist, seed 20261223; `docs/reports/2026-19-rodriguez-strategy-optimisation.md`), in team points against the model's plan (MEDIUM to lap 29, then HARD):
  - **lap-time costs:** one stop finishing on softs, +6.70 [6.31, 7.10];
  - **plan-choice costs:** MEDIUM then two sets of HARD, +0.33 [0.07, 0.58]. The one-stop soft finishes lose about 9 to 10 points.
  - **The contingency rules alone** are worth +3.96 and +4.38.
- **How to read it:**
  - **The soft-finish gain is suspect.** The rivals plan as real teams did, so the gain assumes all of them are wrong about their tyres.
  - **The two-stop edge is not reliable either.** An extra stop costs about 1 s of traffic in the engine, while teams behave as if it costs 34 s beyond the pit loss. This answers R-27's open check: the engine does not reproduce the stop premium.
  - **So nothing found here is a dependable improvement on MEDIUM to HARD with one stop.** What does pay under both sets of costs is reacting to Safety Cars.
- **Speed.** Building a race fell from about 70 s to 20–35 s (the earlier races are fitted in parallel, with identical parameters). A race whose rivals draw plans runs 22% faster (only the drawn plans are decoded; identical results). The whole example takes about 5 minutes with 8 workers.
- **Storage for optimiser runs, approved 2026-12-23** (brief 12 asks for summaries, seeds and the configuration hash only). A new record beside experiments, which stay as they are: `data/optimisations/<UTC timestamp>-<event>-<hash>/`:
  - `manifest.json`: schema 1; event, snapshot, engine, model and code versions; parameter hashes per set of tyre costs; settings, objective, seeds; each finalist's plans and rules;
  - `screening.parquet`: a row per plan, round and set of tyre costs, with its simulations, mean, paired difference from the best and interval, and whether it was kept, dropped or cut;
  - `final.parquet`: a row per finalist, simulation, car and set of tyre costs, with position, points, status, stops and the time in the pits, on tyres, in traffic and under neutralisations;
  - `report.md`.

  Any single race can be run again from the plan, the seed and the simulation index. Expected size: a few MB, against about 72 MB for a named experiment.

### D-058 Reports, one race in detail, history, and stored optimiser runs (Stage 7a)
- **Date:** 2026-12-23 · **Status:** decided · `strategy/records.py`, `cli/inputs.py`, `cli/report_commands.py`, `reporting/` (`header`, `race`, `aggregate`, `history`, `stats`); `experiments/storage.py`, `data/snapshot.py`, `data/history.py`; MATHS.md 15; CONTRACTS.md 6.5
- You approved the optimiser-run format and asked for 6b to be committed (`c739711`) and the work to continue.
- **Stage 7 is split:** 7a is the text reports, `inspect`, history and stored optimiser runs; 7b is graphs and exports. No package is needed: matplotlib and openpyxl are already locked.
- **`f1sim simulate` runs real races.** `--event` alone is the current model's forecast (v5b). With `--strategy` or `--tyres` it is the race strategies are scored in (D-057), so its races are the ones `f1sim compare` scores; at Mexico City the 1,000 races are identical. Holdout races are refused.
- **`f1sim inspect` runs the race again** from the manifest and checks its hash, rather than reading the stored laps. That gives every car's time split; the stored tables hold it only for the primary cars. An experiment from an older engine is read from its tables instead.
- **Where the time went is a sum, not a model.** The gap between two cars is the difference of their starting slots plus the difference of each recorded cause. The code refuses to print a split that does not add up.
  - **Car and driver pace are one row.** The first version listed them apart and explained a gap by "car pace −63.1 s, driver pace +62.9 s". Two drivers share a car, so the data do not separate the two (MATHS.md 1.2), and such a pair says nothing.
  - **By segment:** the engine runs whole laps, so segment gains come from telemetry (`f1sim segments explain`), as the reports say.
- **Percentiles and medians have order-statistic intervals.** Best and worst outcomes are given with how often they came, because more simulations always find more extreme ones.
- **Experiments are compared simulation by simulation only when they share the race, the cars, the seed, the engine and the uncertainty switch;** otherwise with a Welch interval. The report says which was used and why, and lists what differs in the inputs. It warns when more than the plans differ.
- **The missing-history warning.** Without the 2023–2025 race history (D-051) in the raw cache, the same snapshot gives different Safety Car rates and pit-lane time, silently. I met this in a copied data folder. The commands now warn.
- **Stored optimiser runs repeat exactly.** `f1sim optimise` stores by default (`--no-store` skips it). A finalist's race is rebuilt from the snapshot the run names, and refused if the inputs' hashes differ.

### D-059 Experiment schema 4: a slimmer lap table, and the model's name (Stage 7a)
- **Date:** 2026-12-23 · **Status:** decided; you approved both changes at the 7a checkpoint · `experiments/storage.py`, `experiments/experiment.py`, `cli/inputs.py`; CONTRACTS.md 6.2, 6.3
- **Four lap columns are no longer stored:** `s1_s`, `s2_s`, `s3_s` (a fixed split of the lap) and `gap_to_leader_s` (the time behind the first car to complete that lap). `read_table` puts them back, so every reader sees the same table.
  - **Checked first:** they come back bit for bit in all six stored experiments (8.1 million rows). Each column is also checked when it is written, and kept if it would not come back exactly.
  - **Size:** a real 1,000-race experiment takes 26.9 MB instead of 70.0. All nine tables of the same run in the old and new formats are identical when read. Reading the whole lap table takes 0.12 s instead of 0.07 s.
  - **Not dropped:** the lap time and the race time at the line. One follows from the other only up to rounding.
- **`estimation_model` in the manifest** names the model that made the parameters (`v5b`); it is null for the demo. The manifest's `model_version` has always been the engine's label. It is outside `config_hash`, which covers what determines the results.
- **Older experiments** read as before; nothing stored was rewritten.
- The regression hashes are of race results, not files, so they are unchanged.

### D-060 Graphs and exports (Stage 7b)
- **Date:** 2026-12-23 · **Status:** decided · `reporting/style.py`, `reporting/charts.py`, `reporting/export.py`, `validation/calibration.py`, `cli/export_commands.py`; `estimation/explain.py`, `strategy/records.py`, `strategy/report.py`; MATHS.md 15, CONTRACTS.md 7
- **Three commands.** `f1sim plot RECORD` draws graphs and `f1sim export RECORD` writes files, for an experiment, an optimiser run or a backtest. With `--sim` or `--pick` they work on one of its races, as `f1sim inspect` does. `f1sim segments map EVENT` draws the segment graph, on its own because it is measured and not simulated. `f1sim compare --plot FILE` draws a comparison that is not stored.
- **The six kinds of graph the brief asks for:** finishing positions (Ferrari's cars, and every car as a grid), position and gap by lap, tyre stints, strategies with intervals, the segment map, and calibration.
- **A graph carries its facts.** An image is passed around without its report, so the header's facts are printed under it and kept in the file's metadata. A synthetic run has the banner across the top.
- **No statistics in the drawing code.** The numbers come from the functions the reports use, and the tests compare the two.
- **Colour.** Ferrari's cars and the car compared with them keep the same three colours in every graph; the rest are grey. Blue and red mean better and worse only when the interval excludes 0; otherwise the mark is grey. The palettes were checked by calculation for colour-blind sight, and a test repeats the check. Tyre compounds follow the sidewall colours, with the letter printed too.
- **The segment map runs along the lap's distance, not over a circuit outline.** The frozen telemetry has speed, throttle and brake, but no positions. An outline would need OpenF1's `location` data: a new kind of download, so it is yours to decide. Each segment now has an interval of its own (the laps resampled, as in D-047).
- **Calibration groups were set before looking:** ten equal bins of probability; from the top down, a bin with fewer than 10 forecasts joins the next. Wilson intervals treat the cars as independent, which they are not, and the graph says so.
- **What an export promises:** a missing value is an empty cell or null, never 0; full precision in CSV, JSON and Parquet; the run's facts in `about.json`, in the workbook's first sheet and in every JSON file. Files of a synthetic run have names that start with `SYNTHETIC-`, because a CSV has no room for a banner.
  - **Tables above 100,000 rows** (laps, events and attribution of a 1,000-race experiment) go into CSV, XLSX and JSON only when named with `--tables`; Parquet always has them. Excel cannot hold the lap table at all (1,048,576 rows), and the command says so rather than cutting it.
  - **Your files are safe:** a folder that holds anything but an export of the same record is refused. The default is `data/exports/<record>/`, which is git-ignored.
- **Regulations, scenario and the share of estimated parameters are now in the `compare` and `optimise` reports.** Brief 14 asks for them in every report header, and those two had been without them since Stage 6. Runs stored earlier keep the header they were written with.
- **No package was added.** matplotlib and openpyxl were already locked.

### D-061 A race is run again until its flag stops moving (Stage 7b)
- **Date:** 2026-12-23 · **Status:** decided · `engine/race.py` (`simulate_race`); corrects D-050
- **Found by** `f1sim compare` at Mexico City with seed 20261223: integrity check 11 stopped simulation 732 of the soft-finish strategy, because a car had passed two others under the last lap's Safety Car. The fault dates from Stage 5a.
- **Cause.** A lapped car's retirement after the flag makes the engine run the race again with the flag time known. Without that retirement the Safety Car's pace, the median of the cars running, changed, and the flag fell 0.046 s later. Another lapped car had started its last lap between the two times. It was taken for a car that had finished, so it did not queue.
- **Fix.** The re-run repeats until the flag time it was given is the one it finds, still at most three times. The comment had always said "until nothing changes"; the code did not check it.
- **What it changes, measured:** of 24,000 races at Mexico City (three seeds, four strategies, both sets of tyre costs), 1,232 need a re-run, 141 of them a second one, and one race comes out differently: the one that had failed.
- **The engine label stays `stage5d-weather`,** because the stored records still hold: all 1,000 races of the stored experiment give the same hash, and all 28,000 of the stored optimiser run the same rows.
- **The current model stays v5b.** The two backtests behind that choice (`20261116T203518Z-backtest-1b217485`, `20261117T130440Z-backtest-94ec9b51`; 17 races, 1,000 simulations, v2, v5 and v6 with their variants) were repeated: every forecast, metric and outcome is identical.
- **What cannot settle.** If the retiring car itself starts its last lap between the two flag times, each time leads to the other. None of the 24,000 did this, so at first the limit ended the search and the integrity checks judged the race.
- **Amended in Stage 8a.** One of the 130,000 races of a sensitivity run did it and failed check 11. Such a race is now run once more with the later flag, and the car between the two times finishes its lap instead of retiring. The later flag then stands, and the car queues like the others.
- **What the amendment changes, measured.** Of 379,000 races run again, three take the new path: the one that failed, and one each at Miami and Montreal in the first v7 backtest. No stored result changes: both v7 backtests, the stored experiment (1,000 race hashes) and the stored optimiser run (28,000 races) are identical. The engine label stays. The backtests of v1 to v6 were not repeated for this; v5b's own rows are among those that were.

### D-062 Stage 8 split; the calibration review and model v7
- **Date:** 2026-12-23 · **Status:** variants declared before any result · `estimation/v7.py`, `config/model_v7.yaml`, `models/params.py`; MATHS.md 1.5
- **Stage 8 is split:** 8a is the calibration review and the sensitivity analysis, on the 17 scored races; 8b the holdout evaluation, once, after rounds 21 to 23 are frozen with your permission; 8c performance, README and user guide. The model has to be final before 8b, so 8a comes first.
- **Why look at pace.** R-28 rests on 14 forecasts. The pace errors behind the forecasts are 184 team and 344 driver observations, so they can show a cause that 17 winners cannot.
- **What the errors show** (walk-forward, 17 scored races, holdout untouched):
  - Models v1 to v6 use the root mean square of the earlier errors as the sd of a normal: 0.61% of the lap for teams and 0.48% for drivers over all 17. A robust sd is 0.44% and 0.27%. Excess kurtosis is 7.4 and 9.3 (normal: 0).
  - The errors are largest for the slowest quarter of the teams (0.91%), against 0.36% to 0.59% for the others.
  - Interlagos, wet, has 1.60% for teams and 1.53% for drivers. It would widen every later forecast.
- **Hypothesis:** a few large misses, mostly by slow cars and in one wet race, make the model too unsure about the front of the field.
- **Declared variants (D-045), before any result.** All are model v5b with only the distribution of the pace errors changed; the point estimates are the same. The scale is estimated walk-forward with the priors of v1.
  - **v7:** Student-t with 4 degrees of freedom, one scale for the teams and one for the drivers. The tails stay; they stop widening the centre.
  - **v7b:** v7 with separate scales for the faster and the slower half of the teams by predicted pace, each shrunk toward the common one.
  - **v7c:** a normal with a robust sd (1.4826 x the median absolute error). It ignores the tails.
- **Rule:** D-045 against v5b (RPS falls, position error rises by no more than 0.05). If several pass, the lowest RPS. Win and points calibration are reported but do not decide.
- **Caution.** The hypothesis comes from the same 17 races that test it. Only the holdout gives a clean test.
- **Result** (`20261223T135001Z-backtest-3e7c2404`; details in MODEL_PERFORMANCE.md). RPS against v5b: v7 −0.00007, v7b −0.00021, v7c −0.00012; position error −0.01, +0.01 and −0.01. All pass, and **the rule picks v7b.** A second seed gives v7b −0.00028. The interval over races includes zero.
- **The hypothesis holds only in part.** The favourite's average win forecast rises from 42% to 46%, and favourites won 65% of the races. Most of the gap has another cause, or is luck.
- **You chose v7b** at the checkpoint (D-064).

### D-063 Sensitivity analysis: one parameter at a time, on the same random numbers
- **Date:** 2026-12-23 · **Status:** built; step sizes set before any real race was run · `validation/sensitivity.py`, `config/sensitivity.yaml`, `reporting/sensitivity.py`, `f1sim sensitivity`; MATHS.md 18
- **What it answers.** Brief 8 wants the report to list the estimates that materially change the outcome. The outcome is Ferrari's expected points, or with `--strategy` the points that strategy gains over the model's plan.
- **The problem.** Only car pace, driver pace and retirement rates have a standard deviation from the data. Pit loss, tyre wear, passing, Safety Cars and fuel have none.
- **Decision.** Those move by a judgement: 20% if estimated, 50% if assumed, with exceptions and their reasons in `config/sensitivity.yaml`. Every table and graph marks a judged step.
- **Why not leave them out:** the advice may rest on exactly these. A judged step with a label says more than silence.
- **What it cannot say.** A judged step's effect depends on the step. A large effect means "check this number first", not "this number is wrong".
- **Moved together:** a parameter of the other teams or drivers moves for all of them at once, which keeps the table short. Their errors are independent, so moving all of them the same way overstates them; the report says so. Car pace is moved team by team, because single rivals decide places.
- **Not built:** pairs of parameters, and a full variance decomposition. Both need many times the races.
- **Result at Mexico City** with v7b (reports in `docs/reports/`; v5b gave the same order at the top):
  - *Ferrari's expected points* (27.0) depend first on car pace: one sd of Ferrari's own (0.31 s a lap) is worth +4.4 or −6.0 points, and one of Mercedes' −2.3 or +1.9. Tyre wear of Ferrari against the others comes next (20%: +3.1 or −4.2).
  - *What the soft finish gains* (+0.46 [−0.29, +1.22]) depends first on how often a faster car gets past, `overtake.p_max`: it is assumed, and halving it costs the plan 3.2 points. Next is the wear of the hard tyre (20%: −2.8 or +2.2). Either is enough to change the sign, so the engine cannot yet say whether the soft finish pays.
  - Pit-lane loss moves neither by more than 0.11 points, because every plan here stops once.

### D-064 Model v7b is the current model
- **Date:** 2026-12-23 · **Status:** decided; your choice at the Stage 8a checkpoint ("yes, switch to v7b") · `estimation/models.py`, `estimation/v7.py`, `strategy/environment.py`, `strategy/records.py`
- **Forecasts:** `CURRENT_MODEL` is v7b (D-062). It has v5b's point values; only the spread of the pace errors differs.
- **Strategies** are scored with the same spread under both sets of tyre costs: v7b for the lap-time costs, and **v7d**, v7b's spread on model v5, for the plan-choice costs. v7d is not a forecast candidate.
- **Stored runs keep their own models.** An optimiser run names its models, and `inspect`, `plot` and `export` now build its race with those instead of today's. The run of 7b, made with v5b and v5, was rebuilt and matches its hashes.
- **For the holdout (Stage 8b), declared now:** v7b is the model under test, and v5b is scored beside it. If v5b does better there, that is reported; the model is not changed after seeing the holdout.
- **The Mexico City examples** in `docs/reports/` were run again with v7b at the same seeds.

### D-065 How the holdout is scored: once, by a protocol fixed beforehand
- **Date:** 2026-12-23 · **Status:** declared before rounds 21 to 23 were downloaded and before any holdout race was scored · `validation/holdout.py`, `config/holdout_protocol.yaml`, `f1sim validate holdout`
- **Races:** all six together: rounds 10, 14, 18, 21, 22 and 23 (P-005).
- **Models:** v7b is under test, with v5b beside it (D-064) and the three baselines. Seed 20261112 and 1,000 simulations, as in every backtest.
- **What each forecast may use:** the earlier non-holdout races, through the race-start view. The holdout races stay hidden from each other, as they were while the model was built (D-037). So Abu Dhabi is forecast without Las Vegas and Qatar, which a real forecast would have.
- **The questions, in this order:**
  1. *Does the model do as well on new races?* Each metric's mean over the six is set against the range that six more races like the 17 scored ones would give (95%).
  2. *Does it beat the simple baselines on RPS,* as it did on the 17 (qualifying pace by 0.003, grid order by 0.010)?
  3. *Was the switch to v7b right?* v7b against v5b on RPS and win log loss.
  4. *Are favourites underestimated again* (R-28)? Favourites' average forecast against how many won.
- **What six races can show.** They are a sanity check, as P-005 says. A clear failure would show; a small difference between v7b and v5b will not.
- **Once.** The command refuses a second evaluation, an incomplete holdout and uncommitted code. Its check mode builds and runs every race beforehand, and prints no forecast, result or score.
- **If something breaks:** a fault that stops a race from running may be fixed, is recorded here, and the evaluation then runs. A disappointing score is not a fault. No model changes after the result.
- **Rehearsed** on Suzuka and Miami, pretending they were held out: the forecast equals the ordinary backtest's, and each stays hidden from the other.

**Result (2026-12-23, added after the evaluation; nothing above was changed).** Backtest `20261223T152904Z-backtest-dc0b97c6`, code `9a62729`, run once. Tables in MODEL_PERFORMANCE.md.
1. **As well on new races? Yes, and better than expected.** On 6 of 11 metrics the mean is outside the 95% range on the good side; the other 5 are inside. RPS 0.090 against 0.105 to 0.157. The baselines improved too, so these races were easier to predict. That is an explanation found afterwards, not a test.
2. **Better than the baselines? Yes, in all six races.** RPS is lower by 0.012 than qualifying pace and by 0.024 than grid order.
3. **Was v7b right? The evidence supports it.** RPS lower by 0.0014 (5 of 6 races), win log loss by 0.008 (6 of 6). Position error is 0.02 worse.
4. **Favourites underestimated again? Same direction, not proof.** Forecast 46% on average, 4 of 6 won.
- **Checked because the result was good:** the six forecasts were rebuilt through views that log every read. None of the 437 reads returned a row from after the race start or from another holdout race.
- **A weakness of question 1:** the range treats the six as if drawn from all 17, but they all come from round 10 on, when there is more history. Against the 8 scored races from round 10 on, RPS is still outside the range (0.104 to 0.150).
- **The holdout is now used up.** Any later model needs new races for a clean test.

### D-066 Season lists are refreshed after each race
- **Date:** 2026-12-23 · **Status:** decided · A data fault found before the holdout was scored, fixed as D-065 allows · `data/freeze.py`, `data/normalise.py`
- **What happened.** After rounds 21 to 23 were downloaded, the snapshot build stopped with `CrosswalkError`: car 35 (Vandoorne) in Abu Dhabi's first practice matched no driver. Jolpica's season driver list had been stored on 11 November and was never fetched again. No other entry of the season was affected.
- **What changed.** The driver, team and circuit lists are fetched again when a race has finished since the stored copy. The old copy is kept as a dated version, and a build reads the newest.
- **Checked.** The refreshed list has Vandoorne. For the 20 earlier races the new snapshot differs from the old one only in record-keeping: snapshot id, retrieval date, and how some stand-ins were matched (to the same drivers). Round 20 reproduces its stored backtest exactly.
- **A test was repaired too.** The test that scrambles later races left some cars classified without a position, depending on the row order. It now gives every scrambled car a position.
- **What did not change.** The models, their settings and the protocol of D-065. No holdout result was seen: the error names a driver in a practice session.

### D-067 Faster, with every result unchanged
- **Date:** 2026-12-23 · **Status:** decided · `data/snapshot.py`, `data/asof.py`, `estimation/racepace.py`, `engine/race.py`, `engine/integrity.py`
- **The rule:** a speed-up is kept only if every number stays identical, to the last bit.
- **Preparing a race** repeated two pieces of work:
  - each read of a table worked out again which event every row belongs to; it is now worked out once per table;
  - the choice of the tyre-wear curve built a new design matrix for every fold; it now builds one per curve and picks the rows.
- **In the engine,** work on quiet laps is skipped: no stationary times when nobody stops, no contingency rules when there is no Safety Car or VSC, and one sort for the positions of all laps.
- **Measured on this laptop at Mexico City:**

| | Before | After |
|---|---|---|
| Preparing the race, one process | 35.9 s | 13.6 s |
| Preparing the race, four processes | 12.9 s | 4.9 s |
| The optimiser's races, one process | 144 a second | 184 a second |

- **Checked:**
  - 34 parameter sets (v5b and v7b at the 17 scored races) have the hashes stored with the earlier backtest;
  - 7,200 races have the same fingerprint as before: results, events and integrity checks. They cover five models and the demo, two scenarios, moved grids, rain, red flags and double stacks;
  - the v5b and v7b backtest of 17 races gives the same 69,555 forecasts and scores as the stored one;
  - the Mexico City optimisation (149,392 races) gives the same report, line for line. At its default setting it takes 3 min 43 s.
- **Left alone:**
  - *Compiling the engine (numba).* It would be a heavy dependency, and no single part of the engine dominates.
  - *The tyre-choice fit,* now the slowest step (about 7 s). It repeats almost no work.
  - *The default number of processes.* With 1,000 races, 4 processes take 4.1 s and 8 take 3.8 s, so `simulate` stays at up to 4. `optimise` and `compare` use up to 8.

### D-068 Changing the starting grid
- **Date:** 2026-12-23 · **Status:** decided · `cli/grid_commands.py`, `data/grid.py`, `cli/inputs.py`
- **Why.** The brief asks for user-modified grids. An imported grid could be stored, but nothing used it, and `f1sim grid` was a placeholder.
- **`f1sim grid show --event ID`** puts qualifying, the official grid and the computed grid side by side.
- **`--grid`** on `simulate`, `params` and `sensitivity` takes:
  - `official`, the default;
  - `computed`, from qualifying and the penalties;
  - `user`, the newest grid you imported for the race;
  - moves such as `LEC=1,HAM=5`. The named cars take those places and the others close up in their order.
- **Only the order changes.** Car pace comes from qualifying and earlier races, so a car sent to the back keeps its speed.
- **The stored format does not change.** An experiment already kept its grid and the kind of grid; a changed one is marked `computed` or `user`, and reports say so.
- **Not on `optimise` and `compare`.** A stored optimiser run is rebuilt from the model, not from a stored grid, so a changed grid would be lost without a word.
- **Checked:** the official grid gives the same parameters and results as before; a wrong driver, a repeated place and a place off the grid each give a clear error (`tests/test_grid.py`).

### D-069 The six holdout races can be forecast, and still teach the model nothing
- **Date:** 2026-12-23 · **Status:** decided by you at the 8c checkpoint · `config/holdout.yaml` (`opened`), `estimation/models.py` (`opened_races`)
- **Why.** The holdout was scored once (D-065) and is used up, so refusing rounds 10, 14, 18, 21, 22 and 23 no longer protected a test. It only kept you from choosing them.
- **Open:** `simulate`, `params`, `sensitivity`, `compare`, `optimise` and `strategy validate`, and `inspect` on their stored runs.
- **Unchanged:**
  - *No model learns from them.* Each is forecast from the earlier races outside the holdout, and stays hidden from every other race. So every published number stays valid.
  - *`validate backtest` refuses them,* and the final evaluation cannot be run a second time.
  - *Segments and profiles leave them out,* because their telemetry was never downloaded.
- **The cost:** a forecast of a late race knows less than it could. Letting the model learn from the six would change every later forecast, so it would be a new model version with its own backtest.
- **A later season's holdout is closed** until its file carries an `opened` line.
- **Checked:** for all six races, the parameters equal the final evaluation's (12 of 12 sets), and `simulate` at its seeds gives the same forecasts (2,313 of 2,313 probabilities).

### D-070 The what-if page: a local program that answers with the ordinary engine
- **Date:** 2026-12-23 · **Status:** plan approved by you; all three steps committed (`ede6b25`, `a5d909e`, `fe4b23a`) and released as version 1.1.0 · `f1sim/app/`, `cli/app_commands.py`
- **Why.** You asked for a graphical interface in the browser: what-ifs first, any team, a clean look, simple, and something others could later use. SPEC section 4 foresaw it: "a desktop or web front end can be added later".
- **What it answers:** "What if this driver had started there?", for every completed race and every starter. An answer puts the forecast from the real grid beside the forecast with that driver moved and the others in their order, which is `--grid CODE=PLACE` (D-068).
- **`f1sim app`** runs on your computer and nowhere else.
  - *Python's own web server,* so there is no new package. It listens on 127.0.0.1 only and has three addresses: the page, the list of races, and one answer.
  - *Not made for the internet.* Putting it online would need another server, and a look at the data terms first (R-16).
- **The same numbers as the commands.** The page uses the inputs, the engine and the default model of `simulate`, with 1,000 races. `f1sim simulate --event ID --grid CODE=PLACE --seed 1` repeats any answer.
- **One seed, always 1,** so the same question always has the same answer. The luck in it is then the same every time; the "give or take" says how much that can matter.
- **Every race is prepared once** and kept in `data/cache/app` (git-ignored, 6.6 MB). It is prepared again when the snapshot, the model, its code or settings, or the numerical packages change. An interrupted preparation goes on where it stopped.
- **Answers sharpen:** a first one from 200 races, then in steps up to 1,000. "Before" always comes from the full 1,000, so only the changed side moves (MATHS.md section 15).
- **A question you leave is dropped.** The browser hangs up, and the workers are free within a fraction of a second.
- **The page follows the approved mock-up:** the question as a sentence, the grid as a picture to click, the answer in one sentence, four numbers and the finishing places.
  - *One file* (`page.html`) that loads nothing from the internet. The server also tells the browser to refuse anything from elsewhere.
  - *The answer's sentence is made in Python,* where the tests reach it. It states a change only when it is larger than its give or take (MATHS.md section 15).
  - *Marked as a forecast,* the grey bars too: they are what the model expected from the real start, not what happened.
  - *For everyone:* the grid works with the arrow keys, the bars also come as a table, and screen readers are told the final answer. Light and dark follow the computer's setting.
  - *A driver who missed a race* is replaced by the team's other car there, and the page says so. They are back at the next race they started.
- **The examples are real:** "Try" asks what if a driver had started where they qualified.
  - *Who:* every starter who began at least three places below their qualifying place, 29 this season, all after penalties. The biggest drop comes first, then the better qualifying place.
  - *Three at a time:* those of the chosen race, then the biggest of the season. The page opens with the biggest of all.
- **The real start is the official grid,** published before the race. What happened to a car after that is not in it: Lawson was 7th on the grid in Las Vegas and 21st after one lap.
- **A start from the pit lane** counts as the end of the grid, as in every forecast (D-038), and the page says so. The time lost by waiting at the pit exit is not modelled (GRID-07).
- **Not chosen:**
  - *A web framework* (Flask, Streamlit): a new package for three addresses.
  - *Working out every answer in advance:* about 10,500 questions, some 7 hours of simulation after every change.
- **Checked:** six answers in six races against `simulate` with 1,000 races, all 322 numbers identical; one question for each of the 500 driver-and-race pairs; a clean stop with Ctrl+C, also in the middle of a question or of the preparation. The page: everything it shows against the server's numbers for 40 questions in all 23 races (`tests/test_app.py` and a browser).

---

## Assumptions in force

| ID | Assumption | Replaced when |
|---|---|---|
| A-01 | A regulation issue applies from its issue date | The values themselves are now checked in every 2026 issue (D-034); what remains assumed is only the day each issue takes effect |
| A-02 | ~~Drivers with more than 15 grid places of penalty line up at the back in qualifying order~~ **Confirmed** by the text of B2.5.4(b)(iv), Section B Issue 09 (D-034); the computed grid matches the FIA grid at all 20 races | – |
| A-03 | Two penalised drivers who land on the same temporary grid slot are ordered by qualifying position | The article's wording is read |
| A-04 | The Overtake Detection Gap is 1 second at every event | An FIA event document states it |
| A-05 | The Qualifying Recharge floor is 4 MJ from Section C Issue 20 (2026-08-05). Issues 20 and 21 read "5 4", a tracked change; Issues 16 to 19 read 5 MJ (D-034) | Someone looks at C5.2.10(ii) on the PDF page, or a clean issue is published |
| A-06 | OpenF1's free limit is 30 requests a minute | The source states it. The live probe on 2026-11-10 received no rate-limit headers from OpenF1 or Jolpica |
| A-07 | The pit-lane speed limit was 80 km/h at every 2026 event | Event notes are read |
| A-08 | An event's schedule (its sessions and their times) was public at least 7 days before its first session; `events` and `sessions` rows get that `available_from` | Dated calendar announcements are collected. The one late change known, the Bahrain GP moved to Sepang, was announced on 26 July for a 4 October race |
| A-09 | A session's entry list is public by the session's scheduled start (`entries.available_from`) | The FIA entry-list documents are read (Stage 2c) |
| A-10 | A Safety Car, VSC or red flag deployed within one lap of a retirement was brought out by it (D-050) | Race-control messages are matched to each retirement's cause and place |
