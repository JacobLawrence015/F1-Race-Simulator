# Architecture and module map

Design version 0 (Stage 0), with Stage 1 updates (2026-11-11). Stage 1 built the walking skeleton: `models`, `config`, `engine`, `experiments`, `reporting`, `cli` and the synthetic `demo`. Section 4 marks what exists. `CONTRACTS.md` holds the exact interfaces; this file explains the shape and the reasons.

## 1. The shape in one picture

```
 public sources          your files
 (OpenF1, Jolpica,       (CSV, XLSX,
  FIA PDFs, Pirelli)      JSON, Parquet)
        |                      |
        v                      v
 +--------------------------------------+
 | A. DATA LAYER                        |   raw cache -> validated tables -> snapshots
 |    every record: source, session,    |   all reads go through DataView(as_of)
 |    retrieved_at, available_from      |
 +--------------------------------------+
        |  tables, filtered by as_of
        v
 +--------------------------------------+
 | B. ESTIMATION LAYER                  |   data -> parameters with uncertainty
 |    pace, tyres, fuel, energy,        |   output: ResolvedParameterSet
 |    drivers, cars, circuits, pit,     |   (value + provenance per parameter,
 |    incidents, overtaking             |    content hash)
 +--------------------------------------+
        |  defaults < estimates < user overrides        regulations (versioned files,
        v                                               chosen by event date)
 +--------------------------------------+                         |
 | D. RACE MANAGEMENT                   | <-----------------------+
 |    event, grid, strategies ->        |
 |    RaceConfig (plain numbers only)   |
 +--------------------------------------+
        |  RaceConfig + seed
        v
 +--------------------------------------+        +---------------------------+
 | C. SIMULATION ENGINE (pure)          | <----- | E. STRATEGY OPTIMISER     |
 |    RaceConfig -> RaceResult          | -----> |    candidates, staged     |
 |    no files, no network, no CLI      |        |    evaluation, ranking    |
 +--------------------------------------+        +---------------------------+
        |  RaceResult x N (Monte Carlo runner, seeded, parallel)
        v
 +--------------------------------------+        +---------------------------+
 | experiments: Parquet + manifest.json | -----> | F. REPORTING              |
 +--------------------------------------+        | G. VALIDATION (backtests) |
                                                 +---------------------------+
 H. CLI: a thin layer that calls the components above
 I. WHAT-IF PAGE (Stage 9): the same functions behind a local web page
```

## 2. Components

| | Component | Responsibility | Takes | Gives |
|---|---|---|---|---|
| A | Data layer | Fetch, cache, import, validate, normalise, snapshot, filter by time | URLs, files, mapping files | Validated tables with provenance; `DataView` |
| B | Estimation | Turn tables into model parameters with uncertainty | `DataView`, regulations | `ResolvedParameterSet` |
| C | Engine | Simulate one race | `RaceConfig` | `RaceResult` |
| D | Race management | Assemble an event: grid, cars, strategies, scenario; run integrity checks | Parameter set, grid, strategies | `RaceConfig`; stored results |
| E | Strategy optimiser | Generate and rank strategies | `RaceConfig` template, objectives | Ranked strategies, Pareto front |
| F | Reporting | Statistics, reports, graphs, exports, history | Stored experiments | Terminal text, files, images |
| G | Validation | Backtests, metrics, baselines | Completed races, `DataView(as_of=race start)` | `MODEL_PERFORMANCE.md` entries |
| H | CLI | Parse commands, call the above, print | Command line | Exit codes, output |
| I | What-if page | Prepare every completed race, answer "what if this driver had started there?", serve it on this computer (D-070) | Snapshot, questions from the browser | Answers as JSON; the page |

## 3. The binding rules and how each is enforced

| Rule (brief 5.2) | Enforcement |
|---|---|
| The engine is pure | `f1sim/engine` may import only `numpy`, the standard library, `f1sim/models` and `f1sim/errors`. For that reason the random-number addresses live in `f1sim/models/seeding.py`. A test (`tests/test_purity.py`) scans the engine's imports and fails on anything else. It also fails on calls such as `open` or `print`, and on distinctive regulation numbers written into engine code. |
| Provenance lives at the parameter boundary | `ResolvedParameterSet.to_engine_values()` is the only way numbers reach a `RaceConfig`. The engine's types have no provenance fields. The full set and its hash are stored once per experiment. |
| Configuration is layered | Three ordered layers (defaults, imported or estimated, user overrides). The resolver records which layer supplied each value. `f1sim params diff` reads that record. |
| Regulations are versioned data | YAML files keyed by section, issue and effective date, with per-event overrides. No regulation number appears in engine code; a test greps for a list of known values. |
| Results are deterministic | Every random number is addressed by (master seed, simulation index, purpose, car, lap). Nothing depends on the order in which workers finish. Tests run 1, 2 and 4 workers and compare hashes. |

## 4. Package layout

```
f1sim/
  models/        ids, params (Param, Status, ResolvedParameterSet), event, grid, tyres, strategy, results
  config/        loader (layers), regulations loader
                 regulations/2026/*.yaml   scenarios/*.yaml   defaults.yaml
                 min_data.yaml   source_priority.yaml
  data/          sources/  openf1.py  jolpica.py  fia_docs.py  fastf1_optional.py
                 importers/ (CSV, XLSX, JSON, Parquet + mapping files)
                 cache.py  validation.py  provenance.py  snapshot.py  asof.py (DataView)  grid.py
  estimation/    lap_filter  pace  tyres  fuel  energy  drivers  cars  circuits  pit
                 incidents  overtaking  resolve (builds the ResolvedParameterSet)
  engine/        race (the loop)  lap_model  traffic  overtaking  pit  neutralisation
                 incidents  weather  policies  integrity
  strategy/      spec  validate  optimiser  objectives  compare
  experiments/   seeding  runner  storage  manifest  history
  reporting/     stats  terminal  report  attribution  plots  export
  validation/    backtest  metrics  baselines  holdout
  cli/           main + one module per command
tests/   docs/   reference/ (regulation PDFs, event documents)   templates/
data/    raw/  cache/  processed/  experiments/        (git-ignored)
legacy/  the pre-existing scripts, if you approve P-003
```

**Built in Stage 1** (D-022):
- `models/`: `params`, `race`, `seeding`, `template`.
- `config/`: `layers`, `regulations_loader`, `defaults.yaml`, `regulations/2026/`, `priors/`.
- `engine/`: `race`, `integrity`.
- `experiments/`: `assemble`, `runner`, `records`, `storage`, `experiment`.
- `reporting/`: `stats`, `terminal`.
- `cli/main.py`.
- `demo/`: the synthetic dataset and its generator.
- `tests/`.

**Built in Stage 1b** (D-025): `data/raw_cache.py`, `data/http.py`, `data/plan.py`, `data/freeze.py` and `data/sources/openf1.py`, `data/sources/jolpica.py`. These are the raw-download half of the data layer.

**Built in Stage 2a** (D-026 to D-029): `data/schema.py`, `data/crosswalk.py`, `data/normalise.py`, `data/snapshot.py`, `data/asof.py` (`DataView`), `config/source_priority.yaml`, `config/holdout.yaml` and `cli/data_commands.py`. Snapshots are season-wide, and `DataView(as_of)` makes the cut in time.

**Built in Stage 2b** (D-030): `data/datasets.py`, `data/importer.py` and `templates/`. Imports enter snapshots as `user_<dataset>` tables.

**Built in Stage 2c** (D-031 to D-033):
- `data/sources/fia.py`, with FIA as a third freeze source;
- `data/grid.py`, the computed grid;
- the `grids`, `penalties` and `circuits` tables;
- a PDF-text cache in `data/cache/`.

**Built in Stage 3** (D-037 to D-041): `validation/` (`metrics`, `baselines`, `backtest`, `report`) and `estimation/prerace.py`, `estimation/v0.py`.

**Built in Stage 4** (D-042 to D-049):
- 4a: `estimation/laps.py`, `racepace.py`, `history.py` and `v1.py`; `models/tyre_curves.py`; `validation/components.py`; `data/telemetry.py`.
- 4b: `estimation/traces.py`, `segments.py`, `profiles.py` and `explain.py`; `cli/segment_commands.py`; `config/circuits/2026/`.
- 4c: `config/energy.py` and `energy_model.yaml`; `estimation/season_profiles.py`.

**Built in Stage 5a** (D-050, D-051): `estimation/incidents.py`, `estimation/v2.py`, `config/model_v2.yaml` and `data/history.py`. Neutralisations live in `engine/race.py` rather than a separate `engine/neutralisation` module, because they change how each lap is run rather than adding a step.

**Built in Stage 5b** (D-052): `estimation/pits.py`, `estimation/overtaking.py`, `estimation/v3.py`, `config/model_v3.yaml`, and `map_simulations` in `experiments/runner.py`.

**Built in Stage 5c** (D-053): `estimation/strategy.py`, `estimation/v4.py` and `config/model_v4.yaml`. The policy lives in `engine/race.py` (`_decide_stops`, `_replan`) rather than a separate `engine/policies` module, because it is a few rules evaluated inside the lap loop.

**Built for R-26** (D-054): `estimation/tyre_choice.py`, `estimation/v5.py`, `config/model_v5.yaml` and `validation/plans.py` (`f1sim validate plans`). The engine is unchanged.

**Built in Stage 5d** (D-055): weather in `engine/race.py` (`weather_path`, `_weather_stops`) and `models/race.py` (`WeatherConfig`), rather than a separate `engine/weather` module, because it changes each lap's pace and stops; `estimation/weather.py`, `estimation/v6.py`, `config/model_v6.yaml`; scenario profiles in `experiments/scenarios.py` and `config/scenarios/`.

**Built in Stage 6a** (D-056): the `strategy` package (`files.py`, `evaluate.py`, `report.py`), `cli/strategy_commands.py`, and `estimation/models.py`, the model dispatch the backtest and the strategy tools share. Example strategies are in `templates/strategies/`.

**Built in Stage 6b** (D-057): `strategy/environment.py`, `strategy/pool.py`, `strategy/optimiser.py` and `config/optimiser.yaml`; `f1sim optimise`. `simulate_race` can take its random inputs ready drawn, so plans compared on one simulation share them.

**Built in Stage 7a** (D-058): `strategy/records.py` (stored optimiser runs), `reporting/` (`header`, `race`, `aggregate`, `history`), `cli/inputs.py` and `cli/report_commands.py`. `f1sim simulate` runs real races.

**Built in Stage 7b** (D-060): `reporting/style.py` (the look and the facts every graph shares), `reporting/charts.py`, `reporting/export.py`, `validation/calibration.py` and `cli/export_commands.py`; `f1sim segments map`.

**Built in Stage 8a** (D-062, D-063): `estimation/v7.py` and `config/model_v7.yaml` (the distribution of the pace errors); `validation/sensitivity.py`, `config/sensitivity.yaml`, `reporting/sensitivity.py` and `cli/sensitivity_commands.py`. In `engine/race.py`, a race whose flag time cannot settle is resolved (D-061, amended).

**Built in Stage 8b** (D-065): `validation/holdout.py` and `config/holdout_protocol.yaml`; `f1sim validate holdout`.

**Built in Stage 8c** (D-067, D-068): `cli/grid_commands.py`; the speed work, which changes no result; [`USER_GUIDE.md`](USER_GUIDE.md), whose commands `tests/test_docs.py` checks.

**Built in Stages 9a to 9c** (D-070): the `app` package and `cli/app_commands.py`.
- `app/pool.py`: worker processes that stay open between questions.
- `app/races.py`: the prepared races and when they are out of date.
- `app/answers.py`: one answer from two sets of simulated races, and the examples from real grid drops.
- `app/server.py`: the local web server.
- `app/page.html`: the page. One file that loads nothing from elsewhere: it asks the server and draws the answer.

The layout above is the plan from Stage 0. Where names differ, the lists by stage say what was built. The FastF1 adapter was never needed.

This follows the brief's suggested layout with three changes: `estimation/pit`, `estimation/incidents` and `estimation/overtaking` are added because those parameters are estimated from data like the rest; the engine gains `traffic` and `integrity`; FastF1 becomes `fastf1_optional` (proposal P-001).

## 5. Design choices that shape everything else

### 5.1 One race at a time, arrays across cars

The engine simulates a single race. Inside it, each quantity is a NumPy array with one entry per car (22 today, never hard-coded). The Monte Carlo runner calls the engine once per simulation and spreads simulations over worker processes.

Why not one giant array across all 1,000 simulations? It would be faster but much harder to read, and strategy policies are full of branches (pit now or not, Safety Car or not). The Stage 0 timing check (about 1 ms for a deliberately simple race in a single process) says the simple design has room to spare. The decision is revisited only if Stage 1 or Stage 5 profiling shows a problem.

### 5.2 Time is computed per segment; interaction is resolved per block

Each lap, the lap-time model produces a matrix of segment times (cars × segments) in one step. Sector and lap times are sums of segments, so the three FIA sectors and the segment detail always agree.

Cars can only change order at overtaking zones, at pit entry and exit, and when a car stops. So the track is also cut into **blocks**: runs of segments between those points. Traffic, following and overtaking are resolved once per block, not once per segment. That keeps the cost per lap near 10 array steps instead of 50, with no loss of detail in the times.

### 5.3 Random numbers have addresses

A random number is identified by `(master_seed, simulation, purpose, car, lap or stop index)`. Purposes are a fixed, append-only list: parameter draw, lap noise, tyre variation, pit stop, reliability, driver error, incident, start, overtake, rival policy, weather, safety car. Each (simulation, purpose, car) gets its own NumPy generator built from `SeedSequence(master_seed, spawn_key=(simulation, purpose, car))`, and the numbers for a whole race are drawn up front into fixed-shape arrays.

Consequences:
- A simulation's numbers do not depend on which worker runs it or in what order. (Checked in Stage 0: `SeedSequence(seed).spawn(n)[i]` equals `SeedSequence(seed, spawn_key=(i,))`.)
- Changing one Ferrari's strategy does not shift the numbers any other car receives, or the weather, or the Safety Car draws. That is what makes common random numbers work for strategy comparison.
- Any single race is rebuilt from the manifest plus its simulation index.

### 5.4 Parameter uncertainty is sampled outside the engine

For each simulation the runner draws one set of parameter values from the uncertainty stored in the `ResolvedParameterSet` (purpose "parameter draw"), builds the `RaceConfig` and calls the engine. The engine never sees a distribution. When two strategies are compared, both use the same parameter draw in simulation *i*.

### 5.5 Storage in two tiers

| Tier | Stored | Use |
|---|---|---|
| Named experiment | Manifest, resolved parameters, grid, strategies, and per simulation: classification, lap table (lap and sector times, position, gap, compound, tyre age, fuel, state of charge, flags), stints, pit stops, events. For the Ferrari cars also the time-loss components per lap | Reports, `inspect`, export |
| Screening run (optimiser) | Summary statistics, seeds, configuration hash | Ranking only; any race can be re-simulated on demand |

Full segment times for every car, lap and simulation are not stored (about half a gigabyte per experiment). `f1sim inspect` re-simulates one race and shows them.

Layout: `data/experiments/<experiment_id>/manifest.json` plus one Parquet file per table.

### 5.6 Time-awareness is a property of the data, not of the caller

Every stored record has `available_from`. All reads go through `DataView(as_of)`, which never returns a record whose `available_from` is later than `as_of`, and raises `LeakageError` when a caller asks for a table that lies wholly after `as_of`. Backtests cannot switch this off; there is no "unsafe" read path. One point needs your approval (P-007 in `DECISIONS.md`): timestamped notices published before the start, such as the FIA's rain-risk message, live in the race session's feed but are legitimately known before the race.

### 5.7 Missing is a value

Tables use nullable types; parameters use an explicit `Missing(reason)` marker. No reader, importer or estimator may replace a missing value with zero. Strict mode stops and lists what is missing; best-effort mode fills by the documented hierarchy and records method and uncertainty.

## 6. Command line

| Command | Does | Stage |
|---|---|---|
| `f1sim event list / show` | List the calendar from data; show one event | 2 |
| `f1sim data fetch / import / status / snapshot` | Download and cache; import files; show coverage; freeze a snapshot | 2 |
| `f1sim params show / set / diff` | Inspect parameters with provenance; override; compare with the baseline | 1, 4 |
| `f1sim grid show`, and `--grid` on `simulate`, `params` and `sensitivity` | Official, computed and user-modified grids. **Implemented in Stage 8c** (D-068) | 2, 8 |
| `f1sim strategy new / show / validate` | Manual strategies in YAML | 6 |
| `f1sim simulate` | Run an experiment: `--event`, a real race (**since Stage 7a**), or `--demo`, the synthetic dataset | 1, 7 |
| `f1sim optimise` | Search for strategies | 6 |
| `f1sim compare` | Paired comparison of strategies | 6 |
| `f1sim inspect` | One simulated race in detail. **Implemented in Stage 7a** | 7 |
| `f1sim report` | Aggregate report. **Implemented in Stage 7a** | 7 |
| `f1sim plot` | Graphs of a record or of one race. **Implemented in Stage 7b** | 7 |
| `f1sim export` | A record or one race as CSV, XLSX, JSON, Parquet, report and images. **Implemented in Stage 7b** | 7 |
| `f1sim experiments list / show / compare / reproduce` | History. **Implemented in Stage 7a** | 7 |
| `f1sim validate holdout` | The final evaluation on the holdout races, once. **Implemented in Stage 8b** | 8 |
| `f1sim sensitivity` | Which estimates change the team's points or a strategy's gain. **Implemented in Stage 8a** | 8 |
| `f1sim app` | The what-if page in your browser | 9 |
| `f1sim validate backtest` | Backtests and baselines. **Implemented in Stage 3** (`f1sim/validation/`, `f1sim/estimation/`) | 3 |
| `f1sim segments build / explain / map` | Circuit segmentation from telemetry; a team's segment-level gain and loss at an event. **Implemented in Stage 4b**; the graph in Stage 7b | 4, 7 |
| `f1sim data telemetry` | Freeze OpenF1 car telemetry for chosen sessions. **Implemented in Stage 4a** | 4 |

`argparse` from the standard library (D-008). Every command is a thin function that calls a component, so a desktop or web front end can call the same functions later.

## 7. Dependencies proposed

| Package | Why | Weight |
|---|---|---|
| numpy | Arrays, random streams | Core |
| pandas | Tables in the data, estimation and reporting layers (not in the engine) | Core |
| pyarrow | Parquet (fixed requirement) | Core |
| scipy | Optimisation, distributions, rank statistics | Core |
| matplotlib | Graphs | Core |
| openpyxl | XLSX import and export | Light, pure Python |
| PyYAML | Regulations, strategies, scenarios, circuits | Light |
| requests | HTTP downloads | Light, pure Python |
| pytest | Tests | Development only |
| fastf1 | Optional adapter, only if you enable it | Optional |

Not proposed: typer, statsmodels, scikit-learn, PyMC, numba, hypothesis. None needs a compiler on Windows. Versions are pinned in `pyproject.toml` in Stage 1.

## 8. Deliberately not built

A game or UI, an LLM at run time, a championship simulator, simulation of practice, qualifying or sprint sessions, live in-race use, and any true aerodynamic or power-unit model of the Ferrari.
