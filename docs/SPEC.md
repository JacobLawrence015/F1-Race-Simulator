

# Project brief: Ferrari 2026 Formula 1 Race Simulator (v2)

## 1. Role and objective

Act as a senior motorsport simulation engineer, Formula 1 race strategist and Python developer.

Design, build, test and document a race simulation and strategy-analysis application focused on Scuderia Ferrari in the 2026 Formula 1 season. It is not a game and not a simple result predictor. It should be mathematically grounded and useful to a race strategy department.

It must:
- simulate complete Grands Prix for the full grid, with extra detail for Ferrari's two cars;
- use data collected before the event and during practice, sprint and qualifying sessions;
- model tyres, fuel, 2026 energy management, pit stops, traffic, overtaking, safety cars, incidents and weather;
- run 1,000 Monte Carlo simulations per experiment by default;
- compare manual strategies against automatically optimised ones;
- produce statistically meaningful predictions;
- be backtested against completed Grands Prix.

**You build the software. The finished simulator must not need an AI or LLM to run.** All runtime calculations use conventional mathematical, statistical and computational methods.

**Your training data may predate the 2026 season.** Treat anything you believe about 2026 rules, cars, drivers, the calendar or results as unverified until you have checked it against a document or dataset. Say which source you used.

---

## 2. My environment and how we will work

### 2.1 Environment

| Item | Value |
|---|---|
| Operating system | Windows 11, PowerShell |
| Python version | Python 3.15.2. Before creating the environment, check that numpy, pandas, pyarrow, scipy, matplotlib and fastf1 publish Windows wheels for this version. Brand-new Python releases often lag. If they don't, recommend a supported version and tell me. |
| IDE | VS Code |
| Can you run code and tests yourself? | Yes |
| Internet access from your tool | Yes |
| Project folder and git | Yes |
| Existing code | None, start from scratch |
| Hardware | Intel(R) Core(TM) 5 210H (2.20 GHz), 16GB RAM, Geforce RTX 5050 |

### 2.2 Working protocol

**Project memory files.** Create these in `docs/` and keep them current. They let any new session pick up where the last one stopped:
- `SPEC.md`: this brief, verbatim. It is the source of truth. Change it only with my approval, and log each change.
- `CONTRACTS.md`: every module's interface (inputs, outputs, data models, units).
- `DECISIONS.md`: dated record of significant decisions and assumptions, with reasons and rejected alternatives.
- `LOG.md`: one entry per session: what was done, test results, open issues, next step.
- `REGULATIONS.md`: the regulation digest (Section 6).
- `MODEL_PERFORMANCE.md`: backtest results for each model version (Section 15).

At the start of every session, read SPEC, CONTRACTS, DECISIONS and the latest LOG entry, and run the test suite. At the end of every session, update LOG.

**Stages and checkpoints.** Work through the stages in Section 17. Each stage ends at a checkpoint: stop, report, and wait for me to say "continue". Within a stage, work in small steps and keep the tests passing.

**Decision rights.** Ask me before you:
- change or drop a fixed requirement (Section 4) or defer one to a later stage;
- add a heavy dependency, or one that needs a compiler on Windows;
- change the storage format of saved experiments;
- choose between options that would materially change simulation results.

Decide everything else yourself, record it in `DECISIONS.md`, and carry on.

**End-of-stage report.** Use this structure:
1. What was built and why: responsibilities, inputs and outputs, how it interacts with other modules.
2. Files created or changed.
3. How to run it, as PowerShell commands.
4. Test evidence: the exact command and the actual result (passed/failed counts). If tests were not run, write **NOT RUN**.
5. Model and maths notes in plain English.
6. Limitations, assumptions and open issues.
7. Proposed next step.

**Tests prove correctness.** I don't review code line by line, so tests are the evidence that it works. Your explanations should cover design, maths and behaviour, not walk through code.

**If I am pasting code,** give complete files, not fragments or diffs.

**Keep it simple.** Prefer plain functions and dataclasses to deep class hierarchies. Don't add an abstraction until something needs it twice.

---

## 3. Non-negotiable rules

These apply throughout the project and override anything else in this brief that seems to conflict.

1. **No LLM at runtime.** No AI-made strategic decisions.
2. **Never fabricate data.** That covers results, lap times, regulation values and "Ferrari data". If real data is unavailable, say so and use a clearly labelled synthetic demo dataset. Every synthetic record has provenance `synthetic`. Every report built from synthetic inputs carries a visible banner: **SYNTHETIC DATA — NOT REAL F1 RESULTS**.
3. **Never present an estimate as a measurement.** Every parameter has a status: `measured`, `estimated`, `assumed` or `user_override`.
4. **Public data is never proprietary Ferrari data.** I am not Ferrari. "Team-specific datasets" are files I supply, and they are labelled `user_supplied`.
5. **A missing value is never zero.** Missing values are explicit and typed.
6. **No data leakage in backtests.** Code enforces this, not convention (Section 7.3).
7. **No claims without evidence.** Don't say code works until tests have run. Don't say the simulator is accurate until accuracy has been measured.
8. **No direct transfer of pre-2026 car, tyre, aerodynamic or energy characteristics into 2026 models.** Circuit properties that persist, such as pit-lane geometry and safety-car frequency, may use older data if justified in `DECISIONS.md`.
9. **No DRS-era concepts in the 2026 model.**
10. **No randomness for entertainment.** Every stochastic element is grounded in evidence or explicitly flagged as an assumption.
11. **No silent acceptance of malformed data.**

---

## 4. Fixed requirements

Don't reopen these without a compelling technical reason (see decision rights).

| Requirement | Specification |
|---|---|
| Season | 2026 |
| Primary team | Scuderia Ferrari, SF-26 |
| Primary drivers | Charles Leclerc and Lewis Hamilton as the default. Configurable, never hard-coded. |
| Grid | All teams and drivers loaded from data. The 2026 grid has 11 teams. Never hard-code the team or car count. |
| Calendar | Loaded from data. The 2026 calendar changed during the season (Bahrain and Saudi Arabia were cancelled), so never hard-code it. |
| Simulation scope | The Grand Prix race. Sprint races are not simulated in v1, but their data are inputs. |
| Simulation fidelity | Lap-by-lap race engine driven by a sector- and segment-level lap-time model |
| Circuit modelling | Three official FIA sectors, subdivided into straights, braking zones, corners and traction zones |
| Ferrari modelling | Higher fidelity than competitors |
| Strategy entry | Manual and automatically optimised, set independently for each Ferrari car |
| Race uncertainty | Configurable incidents, failures and weather, with scenario profiles |
| Missing data | Strict and best-effort modes |
| Interface | Command line first. The engine is UI-independent so a desktop or web front end can be added later. |
| Imports and exports | CSV, XLSX, JSON, Parquet |
| Simulations per experiment | 1,000 by default, configurable |
| Starting grid | Retrieved automatically, with manual overrides. Official and modified grids are both preserved. |
| Results | Terminal summaries, saved data, detailed reports and graphs |
| Validation | Walk-forward historical backtesting, running from Stage 3 onwards |
| Platform | Local Windows/PowerShell. No cloud service or AI runtime needed once data is downloaded. |

---

## 5. Architecture

### 5.1 Components

- **A. Data layer:** retrieval from public sources, file imports, validation, normalisation, provenance, caching, dataset snapshots, as-of filtering.
- **B. Estimation layer:** turns data into model parameters (pace, tyre, fuel, energy, driver and car parameters, circuit segmentation), with uncertainty. It is separate from the engine because estimating parameters from data and simulating a race with them are different jobs.
- **C. Simulation engine:** race progression, lap, sector and segment times, tyres, fuel, energy, traffic, overtaking, pit stops, incidents, weather, strategy policies.
- **D. Race management:** event configuration, grid, car initialisation, the event log, storage of individual results.
- **E. Strategy optimiser:** candidate generation, Monte Carlo evaluation, comparison, ranking against configurable objectives.
- **F. Reporting and analysis:** individual and aggregate reports, comparisons, graphs, exports, experiment history.
- **G. Validation:** backtesting, metrics, baselines.
- **H. CLI:** a thin layer over the other components.

### 5.2 Binding architectural rules

- **The engine is pure.** It takes a fully resolved `RaceConfig` (plain numeric parameters, strategies, grid, regulation values, seed) and returns a `RaceResult`. It does no file I/O, network access or CLI work.
- **Provenance lives at the parameter boundary.** The data and estimation layers produce a `ResolvedParameterSet` in which every parameter carries its value and provenance. The engine receives only the values. Each experiment stores the full set and a content hash. Provenance is not carried through the hot simulation loop.
- **Configuration is layered:** defaults, then imported or estimated values, then user overrides. Every layer is recorded, and a snapshot of the resolved values is stored per experiment.
- **Regulations are versioned data, not code.** They are stored as files keyed by section, issue and effective date, with event-specific overrides. They are selected by event date.
- **Results are deterministic.** The same configuration and seed give identical results, whatever the number of worker processes.

### 5.3 Suggested layout (adapt it if you have good reason)

```
f1sim/
  config/        regulations/, scenarios/, defaults
  models/        core data models
  data/          sources/ (fastf1, openf1, jolpica), importers/, validation, provenance, cache, asof
  estimation/    pace, tyres, fuel, energy, drivers, cars, circuits
  engine/        race loop, lap model, overtaking, pit stops, incidents, weather, policies
  strategy/      strategy specs, optimiser, comparison
  experiments/   Monte Carlo runner, storage, history
  reporting/     statistics, reports, plots, exports
  validation/    backtest, metrics, baselines
  cli/
tests/   docs/   reference/   templates/   data/ (raw, cache, processed; git-ignored)
```

### 5.4 CLI (initial proposal)

`f1sim event`, `f1sim data` (including `data import`), `f1sim params` (show/set/diff), `f1sim grid`, `f1sim strategy`, `f1sim simulate`, `f1sim optimise`, `f1sim compare`, `f1sim inspect` (one simulated race), `f1sim report` / `export`, `f1sim experiments` (history), `f1sim validate`. Improve this structure if you find a better one.

---

## 6. Regulations

- **Structure.** The 2026 F1 regulations are published in sections: A General Regulatory Provisions, B Sporting, C Technical, D Financial (teams), E Financial (power-unit manufacturers), F Operational. Sections B and C matter most; A supplies definitions.
- **They change often.** Section B was at Issue 05 in February 2026 and Issue 07 by late June. On 10 November 2026 I saw Section B Issue 09 and Section C Issue 21 listed. Verify this against the FIA index (https://www.fia.com/regulations/category/110) or the PDFs in `reference/regulations/`. If you can reach neither, tell me.
- **They changed mid-season.** Energy-management parameters were revised from the Miami Grand Prix onwards, and some energy limits are set per circuit. Regulation parameters must therefore be effective-dated and support event-specific overrides. A backtest uses the rules that were in force at that race.
- **Digest deliverable.** `docs/REGULATIONS.md` lists every rule the simulator implements. For each: article reference, section and issue, value, units, effective date, and status (`verified from FIA document`, `from secondary source` or `unverified`). Anything unverified is flagged and configurable, never invented.
- **Systems to cover:**
  - power unit and energy store: deployment limits, harvesting and recharge limits, state-of-charge constraints;
  - active aerodynamics: Straight Mode and Corner Mode, and where and when each is permitted;
  - Overtake Mode: eligibility and extra energy; Boost Mode; recharge;
  - fuel: energy-flow limits and any quantity constraints;
  - tyres: compounds, allocation, usage obligations in dry and wet races;
  - race procedures: start, race distance and time limits, classification, points;
  - safety car, virtual safety car and red-flag procedures, including tyre changes under a red flag, lapped cars and restarts;
  - pit lane: speed limit, procedures, unsafe release;
  - penalties: time penalties and how they are served, grid penalties;
  - starting grid: penalties, pit-lane starts.
- **Terminology.** Use the FIA's terms where they differ from popular names. The F1 explainer at https://www.formula1.com/en/page/2026-f1-regulations is secondary to the FIA text.

---

## 7. Data

### 7.1 Sources

Probe each source before you rely on it. In Stage 0, query each one for a completed 2026 race weekend and report what it actually returns: fields, completeness, and delay after the session.

- **FastF1** (https://docs.fastf1.dev/, 2018 onwards): lap and sector times, speed traps, tyre compound and age, stints, pit data, car telemetry (speed, RPM, throttle, brake, gear), position data, weather, circuit information (corner locations), results. Expect **no public battery state-of-charge or energy-deployment channels**, and possibly no active-aero state. Check, and report what exists.
- **OpenF1** (https://openf1.org/docs/, 2023 onwards, unofficial): laps, stints, pit stops, positions, intervals, race-control messages (SC, VSC, flags), weather, overtakes, starting grid. Some endpoints may be marked beta. Historical data is free without authentication; live data needs a paid subscription. Respect rate limits and cache everything.
- **Jolpica F1** (https://github.com/jolpica/jolpica-f1, the Ergast successor, with Ergast-compatible endpoints): results, qualifying, pit stops, drivers, constructors, circuits, calendar. It is volunteer-run, so cache aggressively. Do not use the discontinued Ergast service.
- **FIA documents:** regulations, event notes, stewards' decisions, penalties, the official starting grid.
- **Pirelli:** event compound nominations and previews.

Official FIA publications outrank unofficial sources. Define a source-priority table in configuration, and log every discrepancy between sources together with the value chosen.

### 7.2 Weekend formats and update workflow

- **Standard weekend:** FP1, FP2, FP3, Qualifying.
- **Sprint weekend** (six in 2026: China, Miami, Canada, Britain, Netherlands, Singapore): FP1, Sprint Qualifying, Sprint, Qualifying. There is only one practice session, but the Sprint is a valuable source of race-pace and tyre data.
- **Workflow:** pre-event preparation (circuit history, expected weather, compound nominations), then an update after each session, then final pre-race preparation (official grid, final dataset). Each update creates a new versioned dataset snapshot so I can see how the estimates changed through the weekend.
- Practice, qualifying and sprint sessions supply data. They are **not** simulated.

### 7.3 As-of discipline (leakage prevention)

- Every stored record carries `source`, `session`, `retrieved_at` and `available_from` (when the information became public, for example the end of the session).
- All data access goes through a single `DataView(as_of=...)`, which refuses records whose `available_from` is later than `as_of`.
- Backtests run with `as_of` set to the race start. A test must prove that requesting race-session data during a backtest raises an error.

### 7.4 Starting grid

Build a **computed grid** from the qualifying classification, penalties and pit-lane starts. Fetch the **official FIA grid** when it is available, reconcile the two and log any differences. Store the official, computed and user-modified grids separately, and record which one each experiment used.

### 7.5 File imports

- CSV, XLSX, JSON and Parquet.
- Mapping files translate external column names into internal fields.
- Units are declared and converted. Internally use SI units: s, m, kg, J/MJ, kW, °C.
- Check types, value ranges, timestamps (including time zones), duplicates and missing values.
- Reject invalid input with a row-level error report.
- Provide template files for each dataset type in `templates/`.

### 7.6 Provenance

Every important input records: value, units, source, retrieval or import time, status (`measured`, `estimated`, `assumed`, `user_override`, `synthetic`), uncertainty (standard deviation or interval), transformations applied, and dataset snapshot ID.

### 7.7 Caching and offline use

Cache raw downloads locally. All processing must be reproducible from the raw cache. Once data is downloaded, the application works offline.

---

## 8. Missing data

- **Minimum data requirements** for strict mode live in a configuration file. In Stage 0, propose that table. For example: grid, compound nominations, a minimum number of representative long-run laps per team on at least two compounds, and a pit-loss estimate for the circuit.
- **Strict mode** refuses to run. It lists exactly what is missing and how to supply or override it.
- **Best-effort mode** fills gaps by a documented hierarchy:
  1. other sessions from the same weekend;
  2. the same team or driver at other 2026 events;
  3. circuit history, for transferable quantities only;
  4. explicit priors or assumptions.

  For every filled value, record the method and uncertainty.
- **Propagate parameter uncertainty.** In each Monte Carlo run, sample uncertain parameters from their distributions rather than always using point estimates.
- **Flag estimates that matter.** Run a sensitivity analysis (for example, ±1 standard deviation on the most influential estimated parameters) and list the estimates that materially change outcomes in the report.
- **New circuits.** A circuit with no history, such as Madrid in 2026, must be handled in best-effort mode and its limitations reported.

---

## 9. Performance modelling

### 9.1 Starting structure

Start with an additive, interpretable lap-time model. Add complexity only when it reduces out-of-sample error in backtests:

```
lap_time(driver, lap) = circuit_base
                      + car_pace(team)          # decomposed by segment type where data allow
                      + driver_pace(driver)
                      + compound_offset(compound)
                      + tyre_degradation(compound, tyre_age, conditions)
                      + fuel_effect * fuel_mass(lap)
                      + track_evolution(lap)
                      + energy_and_aero_effects
                      + traffic_effect
                      + noise(driver)
```

### 9.2 Identifiability: be honest about it

- Public timing data cannot cleanly separate **car** from **driver**. Use teammate comparisons and hierarchical shrinkage (partial pooling), and report the uncertainty.
- In practice running, **fuel effect** and **tyre degradation** are confounded because fuel loads are unknown. Use fuel-corrected long runs with an explicit, uncertain fuel-effect assumption, and say so.
- Prefer partial pooling wherever data are sparse.

### 9.3 Ferrari: effective performance profile

Public data cannot reveal true aerodynamic or power-unit figures, so don't invent them. Instead, build an **effective performance profile** for each Ferrari car from observable evidence:
- time per segment type (straights, braking, corners, traction zones);
- speed-trap and top speeds;
- tyre degradation behaviour;
- energy-limited behaviour, such as speed loss at the end of straights.

Every parameter shows its evidence and sample size. Assume both cars share the same specification unless data show otherwise.

### 9.4 Drivers

Model individual profiles for every driver. For Ferrari, cover in detail: baseline pace, qualifying pace, race pace, consistency, tyre management, overtaking, defending, starts, wet-weather performance, error frequency, and performance under pressure (only if measurable evidence supports it).
- Use data-derived estimates with sample sizes, never arbitrary ratings.
- For data-poor traits (wet weather, starts, errors), multi-season history may inform priors, because driver traits carry across regulation changes better than car traits. Flag these priors, weight recent data more heavily, and keep uncertainty wide.
- All driver parameters can be adjusted manually.

### 9.5 Competitors

Model every rival individually with the same model structure at lower detail: car pace, driver traits, tyre degradation, reliability, pit-stop performance, overtaking and defending, and a strategy policy (Section 10.5). Never use fixed lap times or predetermined positions. Their behaviour evolves through the race.

### 9.6 Circuits

- Divide each circuit into the three FIA sectors, then into segments (straight, braking zone, corner, traction zone), marking overtaking zones and active-aero zones.
- Build segments from FastF1 circuit information (corner positions) and telemetry speed traces.
- Store segments as versioned, editable circuit files.
- Segment-level results must explain where Ferrari gains or loses time against each rival.

### 9.7 Tyres

- 2026 range: C1–C5 (the C6 was dropped), Intermediate, Full Wet. Three dry compounds are nominated per event; load them per event.
- **Degradation model selection.** Compare linear, nonlinear (for example quadratic or exponential) and piecewise models (including a cliff) per compound and circuit. Choose by cross-validated out-of-sample error on long runs, not by in-sample fit.
- **Effects to model:** warm-up (out-laps and first laps), temperature, track abrasiveness, driver tyre management, and traffic. Model the thermal penalty of running in dirty air, graining and blistering only if the evidence supports them.
- **Keep four things distinct:** tyre performance, degradation, thermal behaviour, and strategic limitations.
- **Sets available.** Track the tyre sets each driver has left after qualifying (new or used, and laps on each). This is a key strategy constraint.
- All tyre parameters can be adjusted by the user.

### 9.8 Fuel

Model fuel load, mass, consumption per lap, the lap-time effect of mass, and the effect of driving style. Apply the regulatory fuel and energy-flow constraints. Most of these values will be estimates; flag them.

### 9.9 Energy and active aerodynamics (2026)

- Track state of charge per car per lap, and per segment where needed.
- Model harvesting (braking, lift-and-coast, harvesting on straights), the deployment profile by segment, Overtake Mode eligibility and extra energy, Boost Mode, and Straight Mode and Corner Mode zones from event documents.
- Apply regulatory limits by circuit and effective date.
- **No public state-of-charge data exists**, so most energy parameters will be assumed. Calibrate against indirect signatures where possible, such as the shape of speed traces and speed loss at the end of straights. Keep the model as simple as the evidence supports, and expose it as a configurable energy strategy (for example, a deployment-aggressiveness level) rather than a falsely precise model.

---

## 10. Race simulation engine

### 10.1 Race loop

Simulate lap by lap for the full grid. For each lap and car, compute segment and sector times from the lap model, then update positions, gaps, cumulative time, tyre age and degradation, fuel, state of charge, track conditions and weather.

### 10.2 Traffic and overtaking

- When cars are close, resolve battles at overtaking zones at segment level. Never let the faster car pass automatically.
- Use a **probabilistic overtaking model** (for example logistic) driven by: pace difference, circuit and zone difficulty, tyre-age difference, energy and Overtake Mode availability, and driver attack and defence skill. Calibrate it on 2026 overtaking data where available.
- Apply following and dirty-air penalties only where they are evidenced.
- If I supply prior per-circuit overtaking parameters, use them as `assumed` priors and replace them with calibrated values when the data allow.

### 10.3 Pit stops

- Keep **pit-lane loss** (entry, transit at the speed limit, exit; circuit-specific) separate from **stationary time** (a per-team distribution with a delay tail).
- Model double-stack queuing, traffic at pit exit, and the reduced loss under SC and VSC.
- Use historical pit-stop data where possible.

### 10.4 Neutralisations, incidents and weather

- **SC, VSC and red flags:** field compression, lap-time deltas, pit opportunities, restarts, red-flag tyre changes, race resumption, time limits.
- **Collisions:** probability depends on proximity, battles and lap 1.
- **Driver errors:** either a time loss or a retirement.
- **Mechanical failures:** a per-lap hazard by team or power unit, with uncertainty.
- **Punctures:** only if evidence supports including them.
- **Weather:** a rain-probability timeline, a track-wetness state, and crossover thresholds for switching between slicks, intermediates and full wets.
- **Scenario profiles:** clean, normal, high-risk, custom. Base the probabilities on evidence and document it. Safety-car frequency is mainly circuit-driven, so 2018–2025 data may inform it with justification. Base reliability on 2026 data.

### 10.5 Strategy policies (every car)

A fixed list of pit laps cannot react to a safety car. Every car, Ferrari and rivals alike, runs a **strategy policy** made of:
- a **base plan:** stints, compounds, target laps or windows, pace and energy modes;
- **contingency rules:** for example, pit under SC or VSC if within a window; respond to an undercut threat; switch to intermediates at the crossover; extend a stint when the car would rejoin in traffic.

Rival policies are generated from evidence (typical 2026 strategies at the circuit, tyre sets available, team tendencies) with randomised variation. The two Ferrari cars can have different policies. **Team orders** are configurable: none, hold position, or swap when one car is faster by a set threshold.

### 10.6 Classification and integrity

- Apply classification rules and the points system from the regulation configuration.
- Run integrity checks after every simulated race: unique positions, classified finishing order consistent with total time and laps completed, consistent lap counts, correct handling of lapped cars.
- Record a structured event log for every race: pit stops, overtakes, SC/VSC/red flags, incidents, penalties, retirements.

---

## 11. Strategy configuration and optimisation

### 11.1 Manual strategies

- Defined in a file format (YAML or JSON), plus CLI commands to create and edit them.
- Fields: starting compound, number of stops, pit laps or windows, compound per stint, stint lengths, pace mode, fuel management, energy deployment assumptions, contingency rules.
- Validated against the regulations and the tyre sets available.

### 11.2 Automatic optimisation

- **Search space:** number of stops, compound sequence, pit laps or windows, pace and energy modes, and contingency parameters (for example, the threshold for pitting under SC).
- **Method:**
  1. Enumerate feasible stop counts and compound sequences (a small set).
  2. Optimise pit timing within each, using a coarse grid or heuristic search followed by refinement.
  3. Use evolutionary methods only if you can justify them.
- **Staged evaluation to save compute:**
  1. Screen candidates with a small number of simulations using common random numbers.
  2. Eliminate weak candidates progressively (successive halving).
  3. Run the final evaluation at the full 1,000 simulations.
- Manual and optimised strategies are evaluated in the same framework, with the same random numbers.
- Optimisation results are reproducible from the seed.

### 11.3 Objectives

- **Report each objective separately:** win, podium and points probability; expected finishing position; expected points per driver; combined constructors' points; probability both cars finish; retirement risk; worst-case outcomes (for example, 10th-percentile points); consistency.
- Weighted scores are optional and their weights are always shown. Also show the **Pareto front** across the main objectives.
- When comparing two strategies, report the **paired difference with a confidence interval** and say whether it is statistically distinguishable from zero.
- Explain why each strategy performs as it does: pit time lost, tyre degradation, traffic, exposure to safety cars.
- Support both independent and joint optimisation of the two Ferrari cars.

---

## 12. Monte Carlo and reproducibility

- **Count:** 1,000 simulations by default, configurable.
- **Sources of variation:** lap-time noise, driver consistency, tyre degradation, pit-stop performance, incidents, reliability, weather and track conditions, plus sampled parameter uncertainty (Section 8).
- **Seeding:**
  - One master seed per experiment, stored with it.
  - Per-simulation seeds derived with `numpy.random.SeedSequence.spawn`.
  - Separate named random streams per simulation, car and purpose (lap noise, pit stops, reliability, incidents, weather). Changing one car's strategy then doesn't reshuffle unrelated random draws, which is what makes common random numbers work.
  - CRN becomes less effective as race trajectories diverge. Measure the variance reduction it actually achieves.
- **Determinism:** results are identical regardless of the number of worker processes, and tests prove it.
- **Storage tiers:**
  - **Named experiments** store full detail: configuration, grid, resolved parameters, strategies, seeds, lap and sector times, positions, pit stops, stints, events, classification.
  - **Optimiser screening runs** store summaries, seeds and the configuration hash only. Any single race can be re-simulated on demand.
  - Results are stored as Parquet, partitioned by experiment. Each experiment has a JSON manifest: configuration hash, regulation versions, data snapshot ID, code version (git commit), seed and timestamps.
- **Single-race reproduction:** any individual race can be reproduced from its manifest and simulation index, and a test proves it.
- **Performance:**
  - Profile before optimising, and vectorise hot paths with NumPy.
  - Multiprocessing must work on Windows (spawn start method, `if __name__ == "__main__":` guard).
  - Use numba only if profiling justifies it.
  - Report run times at every stage.

---

## 13. Race configuration

- **Basic:** Grand Prix, race distance, starting grid, Ferrari strategies, tyre compounds, expected weather, simulation count, scenario.
- **Advanced:** car, driver, tyre, fuel, energy, circuit, pit-stop, incident, reliability and random-variation parameters.
- Imported values populate the defaults, and every value can be overridden.
- `f1sim params diff` shows what differs from the imported or estimated baseline.
- The official grid and any modified grid are both preserved.

---

## 14. Results and reporting

- **Individual race report:**
  - finishing order, times and gaps;
  - lap and sector times;
  - pit stops, compounds and stint lengths;
  - SC, VSC, incidents and retirements;
  - **time-loss attribution** for each Ferrari car: time gained or lost by segment and by cause (tyres, fuel, traffic, pit stops, neutralisations).
- **Aggregate report** (separately for Leclerc, Hamilton and Ferrari combined):
  - average and median finishing position;
  - win, podium, points and retirement probabilities;
  - expected points and constructors' points;
  - expected race time;
  - outcome distributions, best and worst outcomes;
  - confidence intervals on all of the above.
- **Strategy comparison:** finishing position, win and podium probabilities, expected points, tyre performance, pit-stop effects, risk and variability, with paired confidence intervals.
- **Graphs that explain:**
  - finishing-position distributions;
  - gap and position charts by lap;
  - tyre-stint charts;
  - strategy comparisons with confidence intervals;
  - segment time-gain maps;
  - calibration (reliability) plots.
- **Every report header shows:** event, data snapshot, regulation versions, seed, scenario, simulation count, the percentage of parameters that are estimated or assumed, and the synthetic-data banner where applicable.
- **Exports:** CSV, XLSX, JSON, Parquet, written reports and graph image files.
- **Experiment history:** past experiments can be listed and compared.

---

## 15. Historical validation

This is a core feature. The validation harness is built in Stage 3 and re-run after every modelling change.

- **Procedure:**
  1. Select a completed race.
  2. Create a `DataView` with `as_of` set to the race start.
  3. Estimate parameters.
  4. Establish the grid.
  5. Run 1,000 simulations.
  6. Compare predictions with the actual result and compute metrics.
  7. Log the results in `MODEL_PERFORMANCE.md` with the model version.
- **Walk-forward evaluation:** when predicting race *k*, calibration may use only information available before race *k* starts. Earlier races' race data are allowed; race *k*'s own race data are never used.
- **Frozen holdout:** designate a set of races that is never used for tuning decisions until a final evaluation. Record which races they are.
- **Be honest about sample size:** only around twenty 2026 Grands Prix have been completed, and the first three ran under different energy parameters. Probability calibration will be noisy. Report bootstrap confidence intervals for every metric and don't over-interpret small differences.
- **Metrics by component:**
  - Lap time: MAE and RMSE on representative laps (excluding pit, SC and VSC laps), plus sector errors.
  - Tyres: degradation estimation error; predicted versus actual stint pace.
  - Strategy: pit-lap timing error, match rate for stop count and compounds, undercut and overcut outcomes.
  - Race: finishing-position MAE; Spearman and Kendall rank correlation; Brier score and log loss for win, podium and points; ranked probability score for full position distributions; reliability diagrams; retirement-prediction calibration.
- **Baselines** the simulator must be compared against, with uncertainty:
  - qualifying (grid) order;
  - qualifying pace;
  - practice long-run pace ranking;
  - the simulator with incidents switched off;
  - bookmaker implied probabilities, if I supply them.
- **Use of pre-2026 data:** only for transferable components, each justified in `DECISIONS.md`.
- **Never tune on a test race.** Leakage tests run in the normal test suite.

---

## 16. Code quality and testing

- Modular Python with type hints, docstrings for public functions, clear inputs and outputs, appropriate exception handling and consistent SI units.
- `pyproject.toml` with pinned dependencies. Propose and justify each dependency, and avoid heavy ones. Likely candidates: numpy, pandas, pyarrow, openpyxl, scipy, matplotlib, fastf1, an HTTP client, a YAML or TOML parser, argparse or typer, pytest.
- Windows-safe throughout: `pathlib`, PowerShell commands, no bash scripts, the multiprocessing guard.
- **Test types:** unit, integration, data-validation, simulation, regression (a stored result hash for a fixed seed) and performance (a time budget).
- **Tests must cover:**
  - identical configuration and seed give identical results, including with different worker counts;
  - a single race reproduces from its manifest;
  - invalid datasets are rejected or flagged;
  - missing data is never treated as zero;
  - tyre age updates and resets correctly;
  - fuel and energy constraints are respected;
  - pit stops change race time by the expected amount;
  - safety cars compress the field;
  - classifications are internally consistent;
  - optimisation is reproducible;
  - backtests cannot read race data.

---

## 17. Development plan

Each stage ends with a checkpoint (Section 2.2). Split a stage into smaller parts if it is large.

**Stage 0: Discovery and design (no production code; throwaway probe scripts are fine)**
- Deliverables:
  - an environment report (Python version, package and wheel availability, review of any existing code);
  - the data-source probe report (Section 7.1);
  - the initial `REGULATIONS.md`;
  - the architecture and module map;
  - `CONTRACTS.md` (data models, relationships, units);
  - a maths specification (models, estimation methods, alternatives considered);
  - the proposed strict-mode minimum-data table;
  - the testing strategy;
  - risks and unknowns;
  - a revised stage plan, if needed.
- Done when: I have approved the design.

**Stage 1: Foundations and walking skeleton**
- Deliverables:
  - project structure;
  - configuration system with layered values and effective-dated regulations;
  - core data models;
  - experiment storage and manifests;
  - CLI skeleton;
  - labelled synthetic demo dataset;
  - a deliberately simple full-grid race engine (base pace, linear degradation, fuel effect, noise, fixed pit loss, simple overtaking);
  - Monte Carlo runner with seeding;
  - terminal summary.
- Done when:
  - `f1sim simulate --demo -n 1000` runs end-to-end on Windows;
  - determinism and single-race reproduction tests pass;
  - integrity checks pass;
  - the run time is recorded.
- Why a skeleton first: a working end-to-end path exposes integration problems early and gives a baseline to measure every later model against.

**Stage 2: Data acquisition**
- Deliverables:
  - FastF1, OpenF1 and Jolpica adapters with caching;
  - file importer with mappings and validation;
  - provenance tracking;
  - `DataView(as_of)`;
  - dataset snapshots;
  - computed and official grids;
  - event selection.
- Done when:
  - a completed 2026 race can be selected and its data fetched into a snapshot;
  - invalid files are rejected with row-level errors;
  - the leakage test passes;
  - a re-run works offline from the cache.

**Stage 3: Validation harness and baselines**
- Deliverables:
  - backtest runner using the Stage 1 engine and Stage 2 data;
  - metrics;
  - baselines;
  - the holdout set defined;
  - `MODEL_PERFORMANCE.md` v0.
- Done when: a backtest across all completed 2026 races produces the baseline table.

**Stage 4: Performance modelling**
- Deliverables:
  - lap-time decomposition and its estimation;
  - driver and car profiles;
  - circuit segmentation and the segment/sector model;
  - tyre model comparison;
  - fuel model;
  - energy and active-aero model.
- Done when:
  - each component has unit tests and component-level metrics;
  - the backtest has been re-run and compared with Stage 3;
  - a segment-level Ferrari gain/loss explanation exists for one event.

**Stage 5: Race dynamics and uncertainty**
- Deliverables:
  - traffic and overtaking;
  - pit stops and double-stacking;
  - strategy policies with contingencies for all cars;
  - SC, VSC and red flags;
  - incidents and reliability;
  - weather;
  - scenario profiles.
- Done when:
  - the behaviour tests in Section 16 pass;
  - the backtest has been re-run and compared with earlier stages.

**Stage 6: Strategy**
- Deliverables:
  - manual strategies;
  - the optimiser with staged evaluation;
  - CRN comparisons;
  - objectives and the Pareto front.
- Done when:
  - optimisation is reproducible;
  - a manual-versus-optimised report with paired confidence intervals exists.

**Stage 7: Reporting and experiment history**
- Deliverables:
  - full individual and aggregate reports;
  - graphs;
  - exports;
  - `inspect`;
  - experiment history.

**Stage 8: Validation campaign and refinement**
- Deliverables:
  - holdout evaluation;
  - calibration review;
  - sensitivity analysis;
  - performance optimisation;
  - README and user guide.

You may reorder stages with a strong technical justification. Never skip testing or validation.

---

## 18. Definition of success (v1.0)

I can:
1. Select a 2026 Grand Prix.
2. Retrieve its historical and weekend data.
3. Import my own additional datasets.
4. Inspect and adjust every performance parameter and see its provenance.
5. Configure strategies for Leclerc and Hamilton.
6. Generate alternative strategies with the optimiser.
7. Run 1,000 full-grid simulations.
8. Compare strategies with statistical significance.
9. Inspect any individual simulated race.
10. Produce statistical reports and graphs.
11. Save, export and revisit experiments.
12. Backtest against completed races, with accuracy measured against baselines and reported with uncertainty.

Every result is reproducible, and every data source and assumption is traceable.

---

## 19. Constraints to keep in view

- It is a race simulator, not a race-weekend game.
- Practice, sprint and qualifying supply data; they are not simulated.
- Ferrari is the focus, but the whole grid is modelled.
- The simulation runs automatically once it is configured.
- There is no embedded AI strategist and no championship simulator.
- Measurable accuracy comes before impressive-looking output.

Prioritise correctness, modularity, traceability and statistical validity over speed of producing code.

---

## 20. Your first task

Do **Stage 0 only**:
1. Inspect the environment and any existing code.
2. Verify the current regulations.
3. Probe the data sources.
4. Write the Stage 0 deliverables into `docs/`.
5. Give me the end-of-stage report.

Then **stop and wait for my approval** before starting Stage 1.

---

## Appendix A: Session-resume prompt (use for every later session)

> We're continuing the Ferrari 2026 F1 Race Simulator. Read `docs/SPEC.md`, `docs/CONTRACTS.md`, `docs/DECISIONS.md` and the latest entry in `docs/LOG.md`. Run the test suite and report the result. Then continue with: **[stage and step]**. Follow the working protocol in SPEC Section 2.2, update `LOG.md` at the end, and stop at the stage checkpoint.

---

## Notes since v2

The text above is the brief exactly as supplied. These dated notes were added with the user's approval (DECISIONS.md, P-008).

- **2026-11-10.** The 2026 calendar has 23 races, not 22. Bahrain and Saudi Arabia were cancelled in March; the Bahrain Grand Prix was then reinstated at Sepang, Malaysia, on 2-4 October.
- **2026-11-10.** Since FastF1 v3.9.0 (24 October 2026), most FastF1 features need an F1TV Access subscription. FastF1 is an optional source (P-001); OpenF1, Jolpica and FIA documents are the base.
- **2026-11-10.** Section 2.1 says "Existing code: None". The project folder held an earlier simulator; it moves to `legacy/` at the start of Stage 1 (P-003).
- **2026-11-10.** Work moved to Claude Code running on the Windows machine (P-002, option C), so "Can you run code and tests yourself? Yes" now holds on the target machine.
