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

---

## Assumptions in force

| ID | Assumption | Replaced when |
|---|---|---|
| A-01 | A regulation issue applies from its issue date | Stage 2 compares the issues article by article |
| A-02 | Drivers with more than 15 grid places of penalty line up at the back in qualifying order | B2.5.4(b)(iv) is read in full. The one real case checked (São Paulo 2026) agrees |
| A-03 | Two penalised drivers who land on the same temporary grid slot are ordered by qualifying position | The article's wording is read |
| A-04 | The Overtake Detection Gap is 1 second at every event | An FIA event document states it |
| A-05 | The Qualifying Recharge floor in Section C Issue 21 is 4 MJ | Someone reads C5.2.10(ii) in the PDF |
| A-06 | OpenF1's free limit is 30 requests a minute | The source states it. The live probe on 2026-11-10 received no rate-limit headers from OpenF1 or Jolpica |
| A-07 | The pit-lane speed limit was 80 km/h at every 2026 event | Event notes are read |
| A-08 | An event's schedule (its sessions and their times) was public at least 7 days before its first session; `events` and `sessions` rows get that `available_from` | Dated calendar announcements are collected. The one late change known, the Bahrain GP moved to Sepang, was announced on 26 July for a 4 October race |
| A-09 | A session's entry list is public by the session's scheduled start (`entries.available_from`) | The FIA entry-list documents are read (Stage 2c) |
