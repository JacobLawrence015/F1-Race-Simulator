# Contracts: data models, interfaces and units

Version 0 (Stage 0 design). Nothing here is implemented yet. From Stage 1 this file is updated in the same change as the code it describes; if code and contract disagree, that is a defect.

## 1. Conventions

### 1.1 Units

Internal values are always in these units. Conversion happens once, at import or at display.

| Quantity | Unit | Note |
|---|---|---|
| Time, duration | s (64-bit float) | Never text such as "1:31.172" |
| Timestamp | UTC, time-zone aware | ISO 8601 with `Z` in JSON; `datetime64[ns, UTC]` in tables |
| Distance | m | |
| Speed | m/s | Regulation values stay in km/h in their files, with units declared, and are converted on load |
| Mass | kg | |
| Energy | MJ | |
| Power | kW | |
| Temperature | °C | |
| Pressure | Pa | |
| Probability, share | 0 to 1 | Percent only in reports |
| Tyre age, lap counts | whole laps | |

### 1.2 Missing values

- Tables: nullable column types. A missing value is `NA`, never 0, never an empty string, never −1.
- Parameters: `Missing(reason: str)`.
- Any function that needs a value and receives a missing one raises `MissingDataError`. It does not substitute.

### 1.3 Identifiers

Canonical identifiers come from Jolpica because they are stable across seasons and sources.

| Identifier | Form | Example |
|---|---|---|
| `circuit_id` | Jolpica `circuitId` | `interlagos`, `madring`, `sepang` |
| `event_id` | `<season>-<round, two digits>-<circuit_id>` | `2026-20-interlagos` |
| `session_code` | `FP1`, `FP2`, `FP3`, `SQ`, `S`, `Q`, `R` | |
| `session_id` | `<event_id>:<session_code>` | `2026-20-interlagos:R` |
| `driver_id` | Jolpica `driverId` | `leclerc`, `hamilton`, `max_verstappen` |
| `team_id` | Jolpica `constructorId` | `ferrari`, `rb`, `cadillac` |
| `car_id` | `<team_id>:<driver_id>` for one event | `ferrari:leclerc` |
| `car_index` | Position of `car_id` in the event's entries sorted by `car_id` | Used inside the engine and for random-number addresses; does not change when the grid changes |
| `compound` | `C1` … `C5`, `INTERMEDIATE`, `WET` | |
| `compound_role` | `HARD`, `MEDIUM`, `SOFT` | Mapped to a `compound` per event by the nominations table |
| `experiment_id` | `<UTC timestamp>-<name>-<first 8 of config hash>` | |
| `snapshot_id` | `<event_id>@<UTC timestamp>-<first 8 of content hash>` | |

A `crosswalk` table maps these to OpenF1 `meeting_key`, `session_key`, `driver_number`, `team_name`, `circuit_key` and, if enabled, FastF1 names. An unresolved mapping raises `CrosswalkError`.

## 2. Provenance and parameters

```python
class Status(StrEnum):          # brief rule 3 and section 7.6
    MEASURED = "measured"
    ESTIMATED = "estimated"
    ASSUMED = "assumed"
    USER_OVERRIDE = "user_override"
    SYNTHETIC = "synthetic"

class Origin(StrEnum):          # where the value came from
    PUBLIC_API = "public_api"
    FIA_DOCUMENT = "fia_document"
    USER_SUPPLIED = "user_supplied"   # brief rule 4: files you supply; never called Ferrari data
    DERIVED = "derived"
    DEFAULT = "default"
    SYNTHETIC = "synthetic"

class Layer(StrEnum):
    DEFAULT = "default"; ESTIMATED = "estimated"; OVERRIDE = "override"

@dataclass(frozen=True)
class Uncertainty:
    kind: str                   # "normal", "lognormal", "beta", "interval", "empirical"
    sd: float | None = None
    low: float | None = None
    high: float | None = None

@dataclass(frozen=True)
class Param:
    name: str                   # dotted, e.g. "tyre.C3.deg_linear_s_per_lap.ferrari"
    value: float | int | str | bool | tuple | Missing
    units: str
    status: Status
    origin: Origin
    layer: Layer
    source: str                 # "openf1:laps", "config:defaults.yaml", "user:my_runs.csv"
    retrieved_at: datetime | None
    uncertainty: Uncertainty | None
    sample_size: int | None     # laps, stints, races... as stated in `evidence`
    evidence: str | None        # which sessions and what filter
    transformations: tuple[str, ...]
    snapshot_id: str | None
```

Regulation values map onto `Status` like this: `verified from FIA document` → `measured`; `from secondary source` and `unverified` → `assumed`. The regulation's own status and article are kept in `evidence`.

```python
@dataclass(frozen=True)
class ResolvedParameterSet:
    params: Mapping[str, Param]
    content_hash: str                         # SHA-256 of the canonical JSON of all params

    def to_engine_values(self, draw: ParameterDraw | None = None) -> EngineValues: ...
    def share_estimated_or_assumed(self) -> float: ...
    def diff(self, baseline: "ResolvedParameterSet") -> list[ParamDiff]: ...
    def to_frame(self) -> pandas.DataFrame: ...
```

`to_engine_values` is the only route by which numbers reach a `RaceConfig`. With `draw=None` it returns point values; with a draw it returns one sample from each parameter's uncertainty.

## 3. Data-layer tables

Every table carries these provenance columns: `source`, `retrieved_at` (UTC), `available_from` (UTC), `snapshot_id`, `status`.

| Table | Key | Main columns |
|---|---|---|
| `events` | `event_id` | `season`, `round`, `name`, `circuit_id`, `format` (`standard`, `sprint`), `race_start`, `cancelled`, `scheduled_laps`, `lap_length_m` |
| `sessions` | `session_id` | `event_id`, `session_code`, `start`, `end` |
| `entries` | `session_id`, `car_id` | `driver_id`, `driver_code`, `car_number`, `team_id` |
| `laps` | `session_id`, `driver_id`, `lap_number` | `lap_start`, `lap_time_s`, `s1_s`, `s2_s`, `s3_s`, `speed_i1_mps`, `speed_i2_mps`, `speed_trap_mps`, `is_pit_out`, `is_pit_in`, `stint_number`, `compound`, `tyre_age_laps`, `position`, `under_sc`, `under_vsc`, `yellow_in_lap`, `low_grip` |
| `stints` | `session_id`, `driver_id`, `stint_number` | `compound_role`, `compound`, `lap_start`, `lap_end`, `tyre_age_at_start_laps` |
| `pit_stops` | `session_id`, `driver_id`, `lap_number` | `time`, `lane_time_s`, `stationary_time_s` |
| `race_control` | `session_id`, `time`, `sequence` | `lap_number`, `category`, `flag`, `scope`, `sector`, `driver_id`, `message`, `kind` (parsed: `SC_DEPLOYED`, `SC_IN`, `VSC_DEPLOYED`, `VSC_ENDING`, `RED_FLAG`, `LOW_GRIP_ON`, `LOW_GRIP_OFF`, `OVERTAKE_ENABLED`, `OVERTAKE_DISABLED`, `PENALTY`, `RAIN_RISK`, `OTHER`) |
| `weather` | `session_id`, `time` | `air_temp_c`, `track_temp_c`, `humidity`, `pressure_pa`, `rain_flag`, `wind_speed_mps`, `wind_direction_deg` |
| `telemetry` | `session_id`, `driver_id`, `time` | `speed_mps`, `rpm`, `gear`, `throttle`, `brake`, `lap_number`, `distance_m` (derived) |
| `results` | `session_id`, `driver_id` | `position`, `classified`, `finish_status`, `laps_completed`, `total_time_s`, `points`, `grid_position` |
| `qualifying` | `event_id`, `driver_id` | `position`, `q1_s`, `q2_s`, `q3_s` |
| `penalties` | `event_id`, `driver_id`, `sequence` | `kind`, `value`, `reason`, `document`, `decided_at` |
| `grids` | `event_id`, `grid_kind`, `driver_id` | `grid_kind` is `official`, `computed` or `user`; `position`, `pit_lane_start`, `version` |
| `tyre_sets` | `event_id`, `driver_id`, `set_number` | `compound`, `new`, `laps_used`, `available_for_race`, `method` |
| `compound_nominations` | `event_id` | `hard`, `medium`, `soft`, `mandatory_race_roles` |
| `crosswalk` | `kind`, `canonical_id`, `source` | `source_id`, `valid_for` |

### 3.1 `available_from`

When the information became public.

| Kind of record | `available_from` |
|---|---|
| Per-lap and per-session tables (`laps`, `stints`, `pit_stops`, `results`, `telemetry`, `qualifying`) | The session's actual end, plus a publishing lag per source (setting; default 0 for backtests) |
| Timestamped feeds (`race_control`, `weather`) | The record's own timestamp |
| `grids` (official) | The document's publication time |
| `penalties` | `decided_at` |
| Regulation entries | `effective_from` |
| User-supplied files | Declared in the mapping file; required, no default |

### 3.2 `DataView`

```python
class DataView:
    def __init__(self, store: SnapshotStore, as_of: datetime, snapshot_id: str | None = None): ...
    @property
    def as_of(self) -> datetime: ...
    def table(self, name: str, *, event_id: str | None = None,
              session_id: str | None = None) -> pandas.DataFrame: ...
    def pre_start_notices(self, event_id: str) -> pandas.DataFrame: ...   # needs approval, P-007
```

- `table` returns only rows with `available_from <= as_of`.
- If the caller names a session whose rows are all later than `as_of`, `table` raises `LeakageError`. In a backtest, `as_of` is the scheduled race start, so asking for race laps, stints, pit stops, results or telemetry raises. A test proves it.
- No other module opens processed data files. A test scans imports and file access to prove that too.

## 4. Files people edit

### 4.1 Regulations: `f1sim/config/regulations/<season>/<group>.yaml`

```yaml
- id: EN-07
  name: recharge_limit_designated
  description: Recharge per lap at circuits the FIA designates
  units: MJ
  article: C5.2.10(i)
  versions:
    - {value: 8.0, section: C, issue: 16, effective_from: 2026-02-27, effective_to: 2026-04-27,
       status: verified from FIA document}
    - {value: 7.0, section: C, issue: 17, effective_from: 2026-04-28,
       status: verified from FIA document}
  event_overrides:
    "<event_id>": {value: "<number>", status: unverified, source: "<document read>"}
```

The `event_overrides` entry is a placeholder showing the shape. No per-event value has been read yet.

`load_regulations(season, on_date, event_id) -> dict[str, Param]`. Exactly one version must be in force on `on_date`; none or several raises `RegulationLookupError`.

### 4.2 Circuits: `data/circuits/<circuit_id>.v<n>.yaml`

```yaml
circuit_id: example_circuit   # an invented circuit: every number below only shows the format
version: 1
lap_length_m: 5000.0
source: "FIA circuit map <year>, Document <n>"
status: assumed
sectors_end_m: [1500.0, 3500.0, 5000.0]
pit: {entry_m: 4800.0, exit_m: 300.0, lane_length_m: 400.0}
segments:
  - {id: 1, type: straight, start_m: 0.0, end_m: 400.0, sector: 1,
     overtaking_zone: 1, straight_mode: true, low_grip_straight_mode: true, corner: null}
  - {id: 2, type: braking,  start_m: 400.0, end_m: 480.0, sector: 1,
     overtaking_zone: 1, straight_mode: false, low_grip_straight_mode: false, corner: 1}
  # ... further segments up to 5000.0 m
overtake_mode: {detection_m: 4600.0, activation_m: 4900.0}
```

Rules: segments are contiguous, cover the lap exactly once, and each lies inside one sector. `type` is one of `straight`, `braking`, `corner`, `traction`.

### 4.3 Strategies: `strategies/<name>.yaml`

```yaml
strategy_id: lec-two-stop
car: ferrari:leclerc
base_plan:
  fuel_mode: normal
  stints:
    - {compound: MEDIUM, pit_window: [15, 21], target_lap: 18, pace_mode: neutral, energy_mode: neutral}
    - {compound: HARD,   pit_window: [38, 46], target_lap: 42, pace_mode: neutral, energy_mode: neutral}
    - {compound: MEDIUM, pace_mode: push, energy_mode: attack}
contingencies:
  - {rule: pit_under_safety_car, if_laps_to_window_at_most: 5, min_tyre_age_laps: 8}
  - {rule: pit_under_vsc, if_laps_to_window_at_most: 3}
  - {rule: cover_undercut, if_gap_behind_below_s: 2.5}
  - {rule: switch_to_intermediate_at_crossover}
  - {rule: extend_if_rejoin_in_traffic, max_extra_laps: 3}
team_orders: {mode: swap_if_faster, threshold_s_per_lap: 0.3}   # or none, hold_position
```

`compound` may be a role or a C-number. `validate_strategy(spec, regulations, tyre_sets)` checks the two-specification rule, the sets available, lap ranges and the last stint; it raises `StrategyValidationError` listing every problem.

### 4.4 Import mapping files: `templates/<dataset>.mapping.yaml`

```yaml
dataset: laps
file_format: csv
available_from: "2026-11-07T19:00:00Z"      # required
origin: user_supplied
status: measured
columns:
  Driver:     {field: driver_code}
  LapTime_ms: {field: lap_time_s, units: ms}     # converted to s
  Tyre:       {field: compound_role, values: {S: SOFT, M: MEDIUM, H: HARD}}
timezone: "Europe/London"                         # for any local timestamps
```

`import_file(path, mapping) -> ImportResult`. Invalid input is rejected whole, with a row-level error report (row number, column, value, rule broken). Checks: types, ranges, timestamps and time zones, duplicates on the table key, missing required fields.

## 5. Engine

```python
def simulate_race(config: RaceConfig) -> RaceResult: ...
```

Pure: no file, network or clock access, no global state, no printing. The same `RaceConfig` always gives the same `RaceResult`.

### 5.1 `RaceConfig` (frozen; arrays read-only; `n` = number of cars)

| Field | Content |
|---|---|
| `event_id`, `n_laps`, `lap_length_m` | |
| `seed` | `master_seed`, `simulation_index` |
| `cars` | Arrays of length `n` in `car_index` order: `car_id`, `team_index`, `grid_position`, `pit_lane_start` |
| `circuit` | Segment arrays (`length_m`, `type`, `sector`, `block`, flags), block table, pit geometry, Overtake detection and activation points |
| `pace` | Reference time per segment; car offset per segment type (`n` × 4); driver offset (`n`); lap-noise scale (`n`) |
| `tyres` | Role-to-compound map; per car and compound: offset, degradation parameters, warm-up parameters; sets available per car |
| `fuel` | Start mass, burn per lap, time per kg (`n`) |
| `energy` | Energy-mode table, state-of-charge limits, Recharge limit, Overtake gain parameters |
| `traffic` | Following penalty parameters; overtaking parameters per zone; attack and defence offsets (`n`) |
| `pit` | Lane time, stationary-time distribution per team, queue rule, loss factors under SC and VSC |
| `hazards` | Per-lap failure and error hazards (`n`), collision parameters, lap-1 multipliers |
| `neutralisation` | Safety Car, VSC and red-flag parameters |
| `weather` | Rain-probability timeline, wetness dynamics, crossover thresholds |
| `policies` | One `PolicySpec` per car (base plan and contingency parameters); team-order settings |
| `rules` | Plain regulation values the engine applies: points table, classification threshold, penalty times, tyre rules |

### 5.2 `RaceResult`

| Field | Content |
|---|---|
| `classification` | Per car: `position` (missing if not classified), `classified`, `finish_status` (`FINISHED`, `LAPPED`, `RETIRED`, `DNS`, `DSQ`), `laps_completed`, `total_time_s`, `time_penalties_s`, `points` |
| `laps` | Arrays `n` × `n_laps`: `lap_time_s`, `sector_time_s` (× 3), `cumulative_time_s`, `position`, `gap_to_leader_s`, `compound`, `tyre_age_laps`, `fuel_kg`, `soc_mj`, flags (`pit_in`, `pit_out`, `sc`, `vsc`, `red`, `in_traffic`, `overtake_active`, `low_grip`) |
| `attribution` | Arrays `n` × `n_laps` × components: `tyre_compound`, `tyre_degradation`, `fuel`, `track_evolution`, `energy_aero`, `traffic`, `pit_lane`, `pit_stationary`, `pit_queue`, `neutralisation`, `weather`, `error`, `noise` |
| `events` | Ordered records: `lap`, `race_time_s`, `kind`, `car_index`, `other_car_index`, `detail`. Kinds: `START`, `PIT_STOP`, `OVERTAKE`, `SC_START`, `SC_END`, `VSC_START`, `VSC_END`, `RED_FLAG`, `RESTART`, `COLLISION`, `DRIVER_ERROR`, `MECHANICAL_FAILURE`, `PUNCTURE`, `PENALTY`, `RETIREMENT`, `TYRE_RULE_BREACH`, `TEAM_ORDER`, `WEATHER_CHANGE`, `FINISH` |
| `integrity` | The result of each check below |

### 5.3 Integrity checks, run after every race

1. Classified positions are 1…k with no gaps or repeats.
2. Order agrees with laps completed, then total time including penalties.
3. Each car's lap count equals its last recorded lap; no lap is missing in between.
4. A lapped car's lap count is consistent with the leader's at the flag.
5. Cumulative time equals the sum of lap times plus start offset.
6. Lap time equals the sum of sector times; components in `attribution` sum to the lap time.
7. Tyre age rises by one per lap and resets at a tyre change; compound changes only at a stop or under a red flag.
8. Fuel never rises; state of charge stays within its limits; Recharge per lap stays within the limit.
9. Every classified car in a dry race has used two dry specifications, or carries a `TYRE_RULE_BREACH`.
10. Points sum to the table's total for the classified positions.

A failed check raises `IntegrityError` in tests and is recorded and counted in normal runs.

## 6. Experiments

### 6.1 Random-number addresses

`generator(master_seed, simulation_index, purpose, car_index)` = `numpy.random.Generator(PCG64(SeedSequence(master_seed, spawn_key=(simulation_index, purpose, car_index))))`.

`purpose` is an append-only list of integers: 0 parameter draw, 1 lap noise, 2 tyre variation, 3 pit stop, 4 reliability, 5 driver error, 6 incident, 7 start, 8 overtake, 9 rival policy, 10 weather, 11 safety car. Race-level purposes use `car_index = 65535`. Existing numbers are never reused or renumbered.

### 6.2 `manifest.json`

```json
{
  "schema_version": 1,
  "experiment_id": "...", "name": "...", "kind": "named",
  "created": "2026-11-10T21:00:00Z",
  "event_id": "2026-20-interlagos",
  "config_hash": "...", "params_hash": "...",
  "regulation_versions": {"A": 3, "B": 9, "C": 21},
  "data_snapshot_id": "...",
  "code_version": "git:<commit>", "code_dirty": false,
  "master_seed": 12345, "n_simulations": 1000, "workers": 6,
  "scenario": "normal", "grid_kind": "official",
  "strategies": {"ferrari:leclerc": "lec-two-stop", "ferrari:hamilton": "optimised"},
  "synthetic": false,
  "share_params_estimated_or_assumed": 0.0,
  "platform": {"python": "...", "numpy": "...", "os": "..."},
  "timings_s": {"resolve": 0.0, "simulate": 0.0, "store": 0.0}
}
```

The zeros and example values show the format only.

### 6.3 Stored tables (Parquet, one folder per experiment)

`classification` (`sim`, `car_index`, …), `laps` (`sim`, `car_index`, `lap`, …), `stints`, `pit_stops`, `events`, `attribution` (Ferrari cars only by default), `params` (the resolved set), `entries`. Screening runs store `summary` and the manifest only.

### 6.4 Functions

```python
def run_experiment(template: RaceConfigTemplate, params: ResolvedParameterSet, *,
                   n_simulations: int = 1000, master_seed: int, workers: int = 1,
                   store: ExperimentStore | None) -> ExperimentSummary: ...
def reproduce_race(manifest_path: Path, simulation_index: int) -> RaceResult: ...
def result_hash(result: RaceResult) -> str: ...     # canonical bytes -> SHA-256
```

## 7. Other module interfaces

| Module | Public functions |
|---|---|
| `data.sources.*` | `fetch_event(event_id, cache) -> RawBundle`; each adapter only downloads and caches raw responses |
| `data.snapshot` | `build_snapshot(event_id, raw, as_of) -> snapshot_id`; `list_snapshots(event_id)` |
| `data.grid` | `computed_grid(qualifying, penalties, rules) -> Grid`; `reconcile(official, computed) -> list[GridDifference]` |
| `estimation.resolve` | `resolve_parameters(view: DataView, event_id, mode: "strict" \| "best_effort", overrides) -> ResolvedParameterSet`; in strict mode raises `MissingDataError` listing each gap and how to fill it |
| `estimation.<topic>` | `estimate_<topic>(view, event_id, …) -> list[Param]`, each with uncertainty, sample size and evidence |
| `strategy.optimiser` | `optimise(template, params, objective, search_space, master_seed, budget) -> OptimisationResult` |
| `strategy.compare` | `paired_comparison(summary_a, summary_b, metric) -> PairedDifference` (mean, confidence interval, variance-reduction ratio, verdict) |
| `reporting.stats` | `aggregate(experiment) -> AggregateStats` with confidence intervals |
| `validation.backtest` | `backtest(event_ids, model_version, n_simulations, master_seed) -> BacktestResult` |
| `validation.metrics` | `brier`, `log_loss`, `ranked_probability_score`, `spearman`, `kendall`, `position_mae`, each with a bootstrap interval |

## 8. Errors and exit codes

All errors derive from `F1SimError`.

| Error | Raised when | CLI exit code |
|---|---|---|
| `ConfigError` | Bad or contradictory configuration | 2 |
| `ValidationError` | An imported or downloaded dataset breaks a rule; carries the row-level report | 3 |
| `MissingDataError` | Required data is absent (strict mode), or a missing value reaches a calculation | 4 |
| `LeakageError` | A read asks for information later than `as_of` | 5 |
| `IntegrityError` | A simulated race fails an integrity check | 6 |
| `RegulationLookupError` | No single regulation version applies on the date | 7 |
| `CrosswalkError` | An identifier cannot be mapped | 7 |
| `StrategyValidationError` | A strategy breaks the regulations or uses tyres that are not available | 8 |
