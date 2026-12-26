# Testing strategy

Version 1 (Stage 1, 2026-11-11). The suite lives in `tests/` and runs on the Windows machine:

```powershell
uv run pytest -q
```

Results:
- Stage 1: 78 passed.
- Stage 1b: 90 passed.
- Stage 2a: 124 passed, including the leakage tests on invented data and on the real São Paulo 2026 race (LOG.md, session 2).
- Stage 2b: 151 passed. The importer tests cover every rejection rule with its row and column.
- Stage 2c: 158 passed, including the São Paulo 2026 computed-grid acceptance test on the real FIA documents.
- Stage 2d: 173 passed, including the check of the regulation files against all 13 FIA issues (`tests/test_regulation_check.py`).
- Stage 3: 191 passed (`tests/test_validation.py` adds 18). On the real frozen data, the walk-forward proofs are:
  - **Traced backtest.** Every row read by the prediction path is dated at or before its race start, and none belongs to a holdout event.
  - **Scrambled later data.** Every row published after a race's start is scrambled, and the prediction for that race is unchanged.
  - **Holdout refused.** Asking for a holdout race raises an error.
  - **Reproducibility.** The same seed gives the same backtest with 1 or 2 workers.
  - **Recovery.** Separately, a fit on invented data recovers the planted noise and retirement rate (section 5, Estimation).
- Stage 4a: 204 passed in 157 s. New: `tests/test_stage4.py` (12 tests) plus 1 real-data test. The walk-forward proofs now also cover model v1, which reads earlier races' laps. The new tests check:
  - the engine's degradation table reproduces the linear path exactly;
  - each lap filter removes what it names;
  - race fits recover planted driver, compound, degradation and trend values;
  - cross-validation picks the curve that generated the data;
  - in a sprint, a compound run by one team does not absorb that team's pace;
  - empirical Bayes shrinks small groups more;
  - the common plan equals a brute-force optimum;
  - component metrics are zero for laps the model itself made;
  - the telemetry planner and downloader work against a fake transport.

  The recovery test caught the over-strong compound ridge of D-044.
- Stage 4b: 216 passed in 213 s. New: `tests/test_segments.py` (12 tests). They use a synthetic lap of known layout, driven and sampled like OpenF1 car data, and check:
  - distance, time and segment times;
  - alignment recovers a planted 3.7 s clock offset;
  - stale and gappy laps are rejected;
  - segmentation puts each type where the layout has it and cuts at the sector lines;
  - the circuit file's round trip and validation;
  - sector ends from timed sectors;
  - short pieces are split, not swallowed;
  - the clipping index recovers a planted 4.9% fade, and gives about 0 on a flat straight;
  - team profiles and bootstrap intervals recover a planted corner gap;
  - telemetry follows the leakage and holdout rules.

  On real data: Mexico City segments and its explanation builds; Hungary's stale race telemetry is rejected.
- Stage 4c: 228 passed in 346 s.
  - **`tests/test_energy.py` (7 tests).**
    - Neutral energy changes nothing.
    - Attack spends until empty, then runs neutral; save stores until full, at the Recharge limit.
    - **The brief's "state of charge stays in its window and Recharge per lap never exceeds the limit, in every lap of 200 simulated races"**, with random modes and settings.
    - The Overtake flag matches the gaps, and a pass bonus adds passes.
    - Validation and integrity catch tampering.
    - Schema 2 writes the new columns; a schema 1 table reads them as missing.
  - **`tests/test_season_profiles.py` (4 tests).**
    - The wear multiplier recovers a planted 0.7 and 1.3. The first version read 0.91, which the test caught.
    - Start gains are measured against the slot average.
    - The qualifying gap uses the last segment both reached and skips laps over 107%.
    - A real-data driver table.
  - **A test that every committed circuit file loads.** The Red Bull Ring file had failed on load because of a rounding mismatch.
  - **The regression reference was regenerated** (D-048), with identical mean positions. A Stage 3 test that used Las Vegas as a "not completed" race started failing on 2026-11-13, when the Vegas schedule became public and it turned into a holdout refusal. It now uses an id that cannot exist.

- Stage 5a: 245 passed in 191 s.
  - **`tests/test_incidents.py` (17 tests).**
    - Zero incidents change nothing but the track status.
    - **The brief's "Safety cars compress the field":** a forced Safety Car reduces the field's spread by more than half, to a queue one gap apart, with no order change.
    - A VSC holds the gaps, with one common lap time.
    - A red flag resets the lead-lap gaps to the restart gap; Overtake is off under it and on the lap after.
    - A red-flag restart keeps lapped cars lapped. This was found by the backtest's integrity checks.
    - A retirement and a non-start give the right status, laps, events and missing totals.
    - A late retirement is classified.
    - A retirement brings out a Safety Car on the next lap.
    - A stop is cheaper under a Safety Car or VSC by (ratio − 1) × bypass.
    - 150 random incident races, with cars one and two laps down, pass every integrity check.
    - A race in which every car stops.
    - A lapped car cannot retire after the flag. This was also found by the backtest.
    - Check 11 catches a pass under the Safety Car.
    - `IncidentConfig` validation.
    - Race-control periods end at their message, a red flag or the next deployment.
    - The v2 estimates shrink toward the priors and the field; the variants switch parts off.
    - The assembled `IncidentConfig`, with a drawn hazard clipped at 0.
  - **The schema test** now covers schema 3: a schema 2 attribution table reads `neutralisation` as missing.
  - **The regression reference was regenerated** (D-050). The mean positions are identical, and 40 demo races match the committed 4c engine lap for lap.

- Stage 5b: 255 passed in 369 s.
  - **`tests/test_pits.py` (10 tests).**
    - The default `PitConfig` is the fixed stationary time.
    - The spread and the delay give the expected stationary times.
    - A team's second car waits for the first plus the buffer; different teams never queue.
    - Under a Safety Car, the second car of a double stack waits.
    - Pass counting on hand-made orders: a swap, a neutral lap, a pit stop, two passes.
    - Simulated passes equal the engine's OVERTAKE events.
    - The overtaking scale recovers a planted 2.0, and a strong prior holds it near 1.
    - The pit estimates recover planted medians, spread, delay rate and size, and lane loss.
    - `map_simulations` gives the same results with 1 and 2 workers.
    - The assembled `PitConfig`.
  - **The regression reference** was regenerated for the new engine label only; its result hash is unchanged.

- D-059 (experiment schema 4): 341 passed. `tests/test_experiments.py` adds one test: the four lap columns are not stored, come back bit for bit for the whole table and for one race, and are kept when they would not; an experiment in the old format reads the same.

- Stage 7a: 340 passed, run as five parts side by side in 120 s (`test_validation` in three parts, 19 tests; the real-data and optimiser files, 85; the rest, 236), with an optimisation running.
  - **`tests/test_reports.py` (17 tests).**
    - **The percentile interval** covers at least 95% exactly, by the binomial it rests on, and does not invent an end that does not exist.
    - **The causes add up to the gap** for every pair of cars, stint by stint, in green races and under a Safety Car, VSC, red flag and retirements. Every engine component belongs to exactly one cause.
    - A tyre change under a red flag starts a stint.
    - The race report's text; choosing the best, median and worst race.
    - An older engine's experiment is read from its tables and gives the same time split; a race that no longer matches its hash is refused.
    - The aggregate report's figures; paired differences equal the mean interval of the differences, unpaired ones equal SciPy's Welch interval.
    - A missing 2023–2025 race history is reported.
  - **`tests/test_records.py` (7 tests).**
    - A stored optimiser run has exactly the approved files; every plan of every round is there; plans and rules survive the round trip.
    - Its races can be run again. Changed inputs, another engine and altered results are refused.
    - **`f1sim simulate --strategy` runs the races `f1sim compare` scores,** lap by lap and event by event. The reference plan is not labelled as yours.
    - Command-line inputs, and the history commands on a folder with all three kinds of record.
  - **By hand, at Mexico City:** the 1,000 races of `simulate --strategy two_stop` equal the strategy pool's (points and race times). The published 6b optimisation, run again at the same seed and stored, gives the same report in every number.

- Stage 6b: 314 passed, run as three parts side by side (`test_validation` 19 in 204 s; the real-data and optimiser files 47 in 66 s; the rest 248 in 158 s, with an optimisation running).
  - **`tests/test_optimiser.py` (9 tests).**
    - Every legal plan on the grid is enumerated, within the tyre sets available; moving stops keeps stints legal.
    - Objectives and their weights; an unclassified car is never a win or a podium.
    - **The pool runs exactly the evaluator's races,** with 1 and 2 workers, for any range of simulations.
    - A plan without contingency rules ignores the race's.
    - **Halving** keeps plans that cannot be told apart from the best, and a worse one that wins more; it runs no simulation twice; a budget cut is recorded.
    - **An optimisation is the same with 1 and 2 workers,** is judged on a seed the search never used, and its best plan survives a round trip through a strategy file.
    - The Pareto front, the regrets and the smallest worst case, on planted values.
  - **By hand, at Mexico City:** the full run gives the same report with 6 workers as with 8; an exhaustive screen finds nothing better than the search (D-057); parallel fitting gives the parameters of the serial build.

- Stage 6a: 305 passed in 187 s.
  - **`tests/test_strategy.py` (9 tests).**
    - Stints in both forms, and bad ones refused.
    - Validation catches: a wrong event, stops out of range, TYR-05, energy modes, an unknown compound, contingency without `min_stint_laps`, an unknown late compound, an unknown car, an unknown field.
    - Imported tyre sets are counted.
    - **Applying a strategy** fixes the car's plan, its energy modes and its own policy, and names the file in each parameter's source. A fixed car keeps its plan when the others draw from a menu.
    - **A car's own policy** applies to that car only.
    - **Common random numbers:** the same plan twice gives identical numbers and a paired difference of exactly 0; a different plan gives a variance reduction above 1; 1 and 2 workers agree; the report renders.
    - `strategy create` and `show` from the command line.
  - **The backtest refactor** (`estimation.models`): three races rerun at seed 20261112 gave the stored per-race results; `tests/test_validation.py` (leakage) passes.
  - **`f1sim compare` at Mexico City** gives the same report with 2 workers as with 4.

- Stage 5d: 297 passed in 223 s.
  - **`tests/test_weather.py` (8 tests).**
    - A dry forecast changes nothing: the same lap times and events as without weather.
    - **Rain** brings intermediates at the crossover, spread by each car's margin; the rain and Low Grip events are raised.
    - The penalty is in `tyre_compound`.
    - A car on intermediates is not disqualified under the tyre rule.
    - **A wet start dries:** every car starts on intermediates, returns to slicks below the crossover on its planned compound, and the planned stop waits.
    - **A red flag in the rain** is a free change to intermediates.
    - **The rain chain** has the set rate and persistence.
    - **The wet hazard factor** raises retirements by the expected ratio.
    - Validation, and the assembled weather needs the wet compounds.
  - **`tests/test_scenarios.py` (10 tests).**
    - **Scenarios:** the built-ins load; high_risk scales values and their sds and caps probabilities; clean switches risks off; your overrides win; custom files load, and malformed ones are refused.
    - **Weather inputs:** the per-lap rain probability inverts the race risk; the event probability rises with the risk; the rain scale follows what happened; the pre-start notices give the risk and the grip; the weather facts find tyre-changing rain.
    - The v6 config loads.
  - **`tests/test_cli.py`:** `--scenario` labels the experiment and warns when it changes nothing.
  - **The regression reference** was regenerated for the new engine label only; its result hash is unchanged.

- D-054 (tyre costs from the plans teams chose): 278 passed in 554 s. The machine was busier than in 5c; the new tests take 4 s.
  - **`tests/test_tyre_choice.py` (10 tests).**
    - The plan set is exactly the engine's (`strategy.enumerate_plans`), and its costs agree plan by plan.
    - The start preference and the stop premium only shape the choice. With a tiny severity spread, the probabilities are the plain softmax.
    - The analytic gradient matches finite differences for all ten parameters.
    - The fit recovers planted offsets, wear, start preference, stop premium and temperature from plans drawn from the model.
    - Fits are remembered by their inputs.
    - The tyre values stay in compound order, and a partial theta is refused.
    - The lane-time offset is pooled by v3's rule.
    - **Reading real plans:** stop laps come from the pit table; cars are left out for an early stop, three stops, wet tyres, or stints and stops that disagree; non-finishers are skipped. Neutralised and red-flag laps have the right stop loss. An early red flag restarts the plan, and a wet race is left out.
    - The v5 config loads, and a malformed one is refused.

- Stage 5c: 268 passed in 210 s.
  - **`tests/test_policy.py` (13 tests).**
    - An empty policy follows the plans exactly.
    - A Safety Car brings a stop forward; a car on a young stint waits.
    - A later stop moves to keep the minimum stint.
    - The VSC window.
    - The late free stop for softs.
    - A red-flag tyre change, which uses up the planned stop and costs no lane time.
    - Hold-position team orders.
    - 150 random races with policies, incidents and mixed plans pass every integrity check.
    - Validation, and check 7 catching a tyre reset with no stop.
    - The plan enumeration agrees with v1's search.
    - Menu weights: the alternative's share, legal stints, and moves within three sds.
    - Shrinkage of the variation estimates.
    - The assembled menu and policy: reproducible draws, every plan drawn.
  - **The regression reference** was regenerated for the new engine label only; its result hash is unchanged.

Real-data tests read the local raw cache, are skipped with a printed reason where it is absent, and use only non-holdout rounds. The performance budget is 30 s, because run time on the laptop varies by up to about 2.5 times (LOG.md). The download tests use a fake transport and never touch the network (section 1). Markers: `integration`, `regression`, `performance`, `needs_pyarrow`, `windows`. Since P-002 (option C), tests run where the software lives, so section 2's split between the two places no longer applies.

- Stage 9c: 438 passed, none skipped or failed, run as nine parts side by side in 80 s.
  - **`tests/test_app.py` (1 more test).** The examples are the real grid drops of three places or more, the biggest first; a driver without a qualifying place is left out. The test on a real race now uses Miami, where a car started from the pit lane.
- Stage 9b: 437 passed, none skipped or failed, run as six parts side by side in 108 s.
  - **`tests/test_app.py` (10 more tests).** The answer's sentence states a change only when it is clear, and the line below it says how many races are behind it. The page is served and refers to nothing outside itself. `f1sim app` opens it and ends on Ctrl+C; with `--no-browser` it only prints the address.
  - **In a browser,** outside the suite: every number, name and bar on the page equals the server's answer for 40 questions in all 23 races. Also light and dark, 375 to 1,000 pixels wide, keyboard only, eight quick clicks, and a stopped app.
- Stage 9a: 427 passed, none skipped or failed, run as six parts side by side in 102 s.
  - **`tests/test_app.py` (14 tests).**
    - **Answers:** both sides equal ordinary runs, number by number. Asking in steps gives the same as asking at once. The real start needs no simulation. A first impression from ten races is never impossible: no win without a podium, nothing below zero. Bad questions are refused.
    - **A real race:** Suzuka, prepared and read back from its file, gives the numbers of `f1sim simulate`.
    - **Prepared races:** a file counts only while its key matches and it is complete. The key follows the data, the model, the seed and the number of races.
    - **Workers:** a dropped question frees them. They end with the main process, even when that is ended from outside.
    - **The server:** answers, error messages and refused host names; this computer only; a port is never shared; hanging up drops the question.
  - **On the real records,** outside the suite: 322 numbers of six answers equal `f1sim simulate` with 1,000 races; all 500 driver-and-race pairs give a sensible answer; Ctrl+C stops the app cleanly when idle, during a question and during the preparation.
- After Stage 8c, the holdout opened (D-069): 413 passed, none skipped or failed.
  - **`tests/test_holdout.py` (2 more tests).** Madrid is built without reading a row of Spa or of any other holdout race, and later races learn from the same races as before. Without the `opened` line the holdout is closed.
- Stage 8c: 411 passed, none skipped or failed, run as six parts side by side in 92 s.
  - **`tests/test_grid.py` (7 tests).** Moves keep the other cars in order; pit-lane starters go behind in qualifying order; only the grid of a run changes; bad input gives a clear error; a comparison of two runs names the grid that changed (D-068).
  - **`tests/test_docs.py` (7 tests).** Every command in the README, the user guide and the template notes parses, every link in them leads somewhere, and the guide says what each kind of import does.
  - **`tests/test_stage4.py` (one new).** The faster curve choice equals one that builds a design for every fold (D-067).
  - **On the real records,** outside the suite: every forecast and score of the stored v5b and v7b backtest (69,555 numbers), 34 parameter sets, one optimisation report and the fingerprints of 7,200 races are unchanged by the speed work.
- Stage 8b: 396 passed, none skipped or failed, on the snapshot with rounds 21 to 23, run as six parts side by side in 97 s.
  - **`tests/test_holdout.py` (6 tests).** The evaluation is rehearsed on Suzuka and Miami, pretending they were held out: the forecast equals the ordinary backtest's, and each stays hidden from the other. The check prints no result. A second, incomplete or uncommitted evaluation is refused.
  - **`tests/test_data_freeze.py` (one new).** Season lists are fetched again once a race has finished since the stored copy, which is kept (D-066).
  - **Repaired:** the test that scrambles later races now gives every scrambled car a position; it used to depend on the row order.
- Stage 8a: 389 passed, none skipped or failed, run as five parts side by side in 183 s with a sensitivity run going.
  - **`tests/test_v7.py` (8 tests).** The Student-t deviate equals SciPy's. The scale and the robust sd recover a planted value, and four large outliers move them by less than 8%. The walk-forward errors pooled the old way give v1's sd exactly. Each variant changes only the spread. The strategy races use the current model, and a stored run is built with its own models.
  - **`tests/test_sensitivity.py` (7 tests).** Every estimated or assumed parameter is moved once or listed with a reason. Steps have the right size and sign, and probabilities stay between 0 and 1. A faster Ferrari scores more. A plan gains nothing over itself. One and two workers give the same numbers.
  - **`tests/test_incidents.py`.** A flag that cannot settle now ends in a race where the later flag holds and the car between the two finishes (D-061, amended).
  - **On the real records,** outside the suite: 379,000 races run again after the engine change, with every stored forecast, metric, race hash and optimiser row identical.
- Stage 7b: 374 passed, none skipped or failed, run as five parts side by side in 145 s (19, 85 and 270 tests) with two backtests running.
  - **`tests/test_charts.py` (14 tests).** Every graph's marks are compared with the report's own numbers. No text leaves the image. Synthetic runs carry the banner. The palettes pass the colour-blind and normal-sight limits. A planted gap between two teams comes back from the segment comparison.
  - **`tests/test_export.py` (17 tests).** Values come back bit for bit from CSV, JSON and Parquet, and missing ones stay missing. Text that starts with `=` stays text in Excel. A folder with other files is refused. A stored optimiser run gives the report's statistics. `plot` and `export` run through the command line on an experiment, one race, an optimiser run and a backtest.
  - **`tests/test_incidents.py` (2 more tests).** A race is run again until its flag stops moving (D-061), and a flag that cannot settle still ends.
  - **On the real records,** outside the suite: 1.9 million exported cells and 1.33 million Parquet rows equal the stored tables; 1,904 Brier scores of four backtests repeat from the calibration events to 1e-16.

## 1. Principles

- Tests are the evidence that the code works. A stage report quotes the exact command and the actual pass, fail and skip counts. If tests were not run, it says **NOT RUN**.
- A test that cannot run in a given place is skipped **with a printed reason**, and the skip is counted and reported. Nothing is skipped silently.
- Accuracy claims come only from backtests, never from unit tests.
- No test touches the network. Tests that need real data use small recorded responses stored under `tests/fixtures/real/` (provenance kept) or the labelled synthetic dataset.

## 2. Where tests run

| Place | Python | Has | Lacks | What it can prove |
|---|---|---|---|---|
| The assistant's workspace | 3.13.18, Linux | numpy, pandas, scipy, matplotlib, openpyxl, PyYAML, pytest | pyarrow, fastf1, internet from code | Logic, determinism, engine behaviour, statistics |
| Your computer | 3.15 (or 3.14), Windows 11 | Everything installed | – | All of the above, plus Parquet, Windows multiprocessing, real downloads, run times on your hardware |

Until the working protocol is settled (P-002), every stage report gives both: what the assistant ran, and the one command for you to run.

```powershell
cd C:\Users\jacob\PycharmProjects\F1RaceSimulator
uv run pytest -q
```

## 3. Kinds of test

| Kind | Purpose | Marker |
|---|---|---|
| Unit | One function, one rule | – |
| Integration | Components together: data → parameters → engine → storage → report | `integration` |
| Data validation | Bad files are rejected with row-level errors; missing is never zero | – |
| Simulation behaviour | The engine does what racing logic says it should | – |
| Regression | A stored result hash for a fixed seed | `regression` |
| Performance | A time budget for a fixed workload | `performance` |
| Needs Parquet | Anything reading or writing Parquet | `needs_pyarrow` (skipped with a reason where pyarrow is absent) |
| Windows only | Spawned worker processes on Windows, console encoding, paths | `windows` |

## 4. Tests the brief requires

| Requirement (brief, Section 16) | Test | Stage |
|---|---|---|
| Same configuration and seed give identical results, for any worker count | Run the demo experiment with 1, 2 and 4 workers; all result hashes equal | 1 |
| A single race reproduces from its manifest | Store an experiment; `reproduce_race(manifest, i)` equals the stored race for several `i` | 1 |
| Invalid datasets are rejected or flagged | A file per defect (wrong type, out of range, duplicate key, bad time zone, missing required column); each yields a `ValidationError` naming row and column | 2 |
| Missing data is never treated as zero | A missing lap time stays missing through import, storage and estimation; an estimator given a missing input raises instead of returning a number | 1, 2, 4 |
| Tyre age updates and resets | Age rises by one each lap; resets at a stop and at a red-flag tyre change; never resets otherwise | 1 |
| Fuel and energy constraints | Fuel never rises; state of charge stays in its window; Recharge per lap never exceeds the limit, in every lap of 200 simulated races. **Done in Stage 4c** (`tests/test_energy.py`) | 4, 5 |
| A pit stop changes race time by the expected amount | Same seed with and without one stop in clean air: the difference equals lane loss + stationary time + tyre effects, to a tight tolerance | 1 |
| Safety cars compress the field | Same seed with and without a forced Safety Car: the spread of gaps at the restart is smaller. **Done in Stage 5a** (`test_safety_car_compresses_the_field_and_nobody_passes`) | 5 |
| Classifications are internally consistent | The integrity checks in `CONTRACTS.md` 5.3 (eleven since Stage 5a) pass for every simulated race in the suite | 1 |
| Optimisation is reproducible | Two runs with the same seed give the same ranking and the same final statistics | 6 |
| Backtests cannot read race data | With `as_of` at the race start, asking for race laps, stints, pit stops, results or telemetry raises `LeakageError` | 2 |

## 5. Further tests by area

**Leakage (run in the normal suite, every time).** Every table type is requested for a session after `as_of` and must raise. A scan fails the build if any module other than `data.asof` reads processed data files. A backtest run is traced and the latest `available_from` it touched must not exceed `as_of`.

**Purity of the engine.** An import scan of `f1sim/engine` fails on file, network or data-layer imports. A scan for known regulation numbers in engine source fails if any is hard-coded.

**Regulations.** One version in force for each date in the season; overlapping or missing date ranges fail; the points table sums as expected; an event override replaces only its own parameter.

**Grid.** The computed grid for the 2026 São Paulo Grand Prix equals the FIA Final Starting Grid in all 22 positions (recorded real data). Further cases: two penalised drivers landing on the same slot; a pit-lane start; an unclassified driver allowed to race.

**Provenance.** Every parameter in a resolved set has a status, a source and a layer. A report built from synthetic inputs contains the banner **SYNTHETIC DATA — NOT REAL F1 RESULTS**. Overriding a value changes the content hash.

**Random streams.** Changing one car's strategy leaves every other car's lap-noise, reliability and pit draws unchanged. Adding a purpose does not change existing streams.

**Statistics.** Interval functions are checked against known cases. The paired-comparison function recovers a planted difference and reports a variance-reduction ratio above 1 when outcomes are correlated.

**Estimation.** Each estimator is run on data generated from known parameters and must recover them within its stated uncertainty. Shrinkage: a group with few observations is pulled toward the pooled value more than a group with many.

## 6. Regression hashes across machines

Random numbers from NumPy are identical on Linux and Windows for the same version. Functions such as `exp` can differ in the last decimal place between builds, and a difference that small can flip one overtaking decision.

So the stored hash is tagged with the platform that produced it (operating system, Python and NumPy versions). The reference platform is your Windows machine. On any other platform the regression test compares summary statistics within a tolerance and reports that it did so. A hash is replaced only on purpose, with the reason logged in `DECISIONS.md`.

## 7. Performance

A fixed workload (the demo event, 1,000 simulations) has a time budget set from the first measurement on your laptop plus a margin. The stage report gives the run time at every stage. Profiling comes before any optimisation.

## 8. Not covered by automated tests

- Whether live services still respond as recorded. A separate, manual `f1sim data status --check-live` command covers that.
- Whether a regulation value in a file matches the FIA PDF. That is a human check, tracked in `REGULATIONS.md` section 7.
- Predictive accuracy. That is the validation harness and `MODEL_PERFORMANCE.md`.
