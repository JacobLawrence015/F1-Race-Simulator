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

---

## Assumptions in force

| ID | Assumption | Replaced when |
|---|---|---|
| A-01 | A regulation issue applies from its issue date | Stage 2 compares the issues article by article |
| A-02 | Drivers with more than 15 grid places of penalty line up at the back in qualifying order | B2.5.4(b)(iv) is read in full. The one real case checked (São Paulo 2026) agrees |
| A-03 | Two penalised drivers who land on the same temporary grid slot are ordered by qualifying position | The article's wording is read |
| A-04 | The Overtake Detection Gap is 1 second at every event | An FIA event document states it |
| A-05 | The Qualifying Recharge floor in Section C Issue 21 is 4 MJ | Someone reads C5.2.10(ii) in the PDF |
| A-06 | OpenF1's free limit is 30 requests a minute | The live probe shows the rate-limit headers |
| A-07 | The pit-lane speed limit was 80 km/h at every 2026 event | Event notes are read |

### D-018 Python interpreter on the Windows machine
- **Date:** 2026-11-10 · **Status:** decided · Closes the open point in D-005
- **Observed:** the plain `python` command starts CPython 3.14.7; `py` defaults to 3.15.2; uv 0.12.5 finds both. The five core packages install on 3.15.2 from binary wheels (`LOG.md`, session 2).
- **Decision:** the project uses Python 3.15.2 in a uv-managed `.venv` in the project folder, pinned by `.python-version`. Commands are given as `uv run ...`, which always uses that environment, so it does not matter which interpreter `python` starts.
- **Rejected:** relying on the plain `python` command (it would silently use 3.14.7); a second, hand-made virtual environment beside `.venv` (two environments to keep in step).
