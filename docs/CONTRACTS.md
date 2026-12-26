# Contracts: data models, interfaces and units

Version 1 (Stage 1, 2026-11-11; updated through Stage 3, 2026-11-12). Sections marked **implemented** describe the code in `f1sim/` as it stands; everything else is still the Stage 0 design, with the stage that builds it. This file is updated in the same change as the code it describes; if code and contract disagree, that is a defect. Stage 1 choices that extend the design are listed in `DECISIONS.md` D-022.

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
| `snapshot_id` | `<season>@<UTC timestamp>-<first 8 of content hash>` (D-027) | `2026@20261111T135022Z-50b12a8b` |

A `crosswalk` table maps these to OpenF1 `meeting_key`, `session_key`, `driver_number`, `team_name`, `circuit_key` and, if enabled, FastF1 names. An unresolved mapping raises `CrosswalkError`.

## 2. Provenance and parameters (implemented: `f1sim/models/params.py`, `f1sim/config/layers.py`)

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
    SECONDARY_SOURCE = "secondary_source"   # Stage 1 addition: formula1.com, press releases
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

`to_engine_values` is the only route by which numbers reach a `RaceConfig`. With `draw=None` it returns point values. With a draw (a mapping from parameter name to a standard normal deviate, from `models.seeding.parameter_deviates`) it returns `value + sd × deviate` for every parameter with normal uncertainty. It returns an `EngineValues` object: asking it for a missing or absent parameter raises `MissingDataError`; it never returns 0.

Implemented details:
- `Uncertainty.kind` is `normal` or `t4` (Stage 8a, D-062): Student-t with 4 degrees of freedom, where `sd` is the scale. The deviate in the draw is standard normal for both, and `t4` uses the Student-t value at the same probability.
- A value of `NaN` or `None` is refused; a missing value must be `Missing(reason)`.
- `ResolvedParameterSet` recomputes its content hash when it is built and refuses a mismatch, so a stored set that was edited cannot be loaded.
- Layers: `config.layers.LayeredParameters(defaults, estimated, overrides)`, with `.resolve()` and `.baseline()` (no overrides). `parse_override("NAME=VALUE", baseline)` builds a `user_override` parameter and refuses unknown names and wrong types.

## 3. Data-layer tables (implemented in Stage 2a: `f1sim/data/schema.py`, `normalise.py`, `crosswalk.py`, `snapshot.py`, `asof.py`)

Every data table carries these provenance columns:
- `source` (for example `openf1:laps`);
- `retrieved_at` (UTC, from the raw entry);
- `available_from` (UTC);
- `snapshot_id`;
- `status` (`measured` for source records).

Column types are nullable: `string`, `Int16`/`Int32`, `Float64`, `boolean`, UTC datetimes. The exact columns are in `schema.TABLES`. `schema.validate` refuses missing key or required values and duplicate keys, with a row-level report (`ValidationError`).

| Table | Key | Main columns | Source |
|---|---|---|---|
| `events` | `event_id` | `season`, `round`, `name`, `circuit_id`, `circuit_name`, `locality`, `country`, `format` (`standard`, `sprint`), `race_start` (D-026), `race_start_jolpica`, `first_session_start`, `completed`, `holdout`, `openf1_meeting_key`, `scheduled_laps` and `lap_length_m` (missing until Stage 2c reads the FIA circuit maps) | Jolpica calendar + OpenF1 meetings |
| `sessions` | `session_id` | `event_id`, `session_code`, `session_name`, `openf1_session_key`, `scheduled_start`, `scheduled_end`, `actual_start` (first timed lap), `actual_end` (latest timestamp seen, never before the scheduled end), `has_data` | OpenF1 sessions |
| `entries` | `session_id`, `car_id` | `driver_id`, `team_id`, `driver_code`, `car_number`, `openf1_team_name`, `mapping_method` | OpenF1 drivers + crosswalk |
| `laps` | `session_id`, `driver_id`, `lap_number` | `lap_start`, `lap_time_s`, `s1_s`–`s3_s`, `speed_i1_mps`, `speed_i2_mps`, `speed_trap_mps`, `is_pit_out`, `is_pit_in` (missing where a session records no pit entries), `stint_number`, `compound_role`, `tyre_age_laps`, `position` (race laps, from Jolpica). Flags such as `under_sc`, `under_vsc`, `yellow_in_lap` and `low_grip` arrive with the Stage 4 lap filters | OpenF1 laps, stints, pit |
| `stints` | `session_id`, `driver_id`, `stint_number` | `compound_role`, `compound` (C1–C5 from the event's nomination, or `INTERMEDIATE` and `WET`; missing without a nomination), `lap_start`, `lap_end`, `tyre_age_at_start_laps` | OpenF1 + nominations |
| `pit_stops` | `session_id`, `driver_id`, `lap_number` | `time`, `lane_time_s`, `stationary_time_s`, `jolpica_lane_time_s` | OpenF1 pit, with Jolpica beside it |
| `race_control` | `session_id`, `sequence` | `time`, `lap_number`, `category`, `flag`, `scope`, `sector`, `driver_id`, `message`, `kind`. Kinds: `SC_DEPLOYED`, `SC_IN`, `VSC_DEPLOYED`, `VSC_ENDING`, `RED_FLAG`, `CHEQUERED`, `LOW_GRIP_ON`, `LOW_GRIP_OFF`, `OVERTAKE_ENABLED`, `OVERTAKE_DISABLED`, `PENALTY`, `RAIN_RISK`, `OTHER` | OpenF1 |
| `weather` | `session_id`, `time` | `air_temp_c`, `track_temp_c`, `humidity` (0–1), `pressure_pa`, `rain_flag`, `wind_speed_mps`, `wind_direction_deg` | OpenF1 |
| `results` | `session_id`, `driver_id` | Race and sprint: `team_id`, `car_number`, `position`, `position_text`, `classified`, `finish_status` (`FINISHED`, `LAPPED`, `RETIRED`, `DNS`, `DSQ`, `NOT_CLASSIFIED`), `status_text`, `laps_completed`, `elapsed_time_s`, `points`, `grid_position`, `pit_lane_start` | Jolpica (priority), checked against OpenF1 |
| `qualifying` | `session_id`, `driver_id` | `team_id`, `car_number`, `position`, `q1_s`, `q2_s`, `q3_s` | Jolpica |
| `lap_positions` | `session_id`, `driver_id`, `lap_number` | `lap_time_s`, `position` | Jolpica laps (race) |
| `positions`, `intervals`, `overtakes` | session, driver(s), `time` | OpenF1 position changes; gaps (`gap_to_leader_s`, `interval_s`, `laps_behind_leader`, `laps_behind_ahead`); position-change records | OpenF1 |
| `telemetry` | – | – | Stage 4 |
| `grids` | `event_id`, `session_code`, `grid_kind`, `driver_id` | `car_number`, `position` (missing for a pit-lane start), `pit_lane_start`, `document`. `grid_kind`: `official` (FIA Final Starting Grid, races and sprints) or `computed` (races only; from Jolpica qualifying and the official grid's penalty notes, over the official grid's field of cars; D-031, D-033). Your own grids are in `user_grid` | FIA documents; computed |
| `penalties` | `event_id`, `session_code`, `note_index`, `car_number` | `driver_id`, `grid_places`, `back_of_grid`, `pit_lane`, `note`, `document` | FIA Final Starting Grid notes |
| `circuits` | `event_id` | `lap_length_m`, `sector1_m`–`sector3_m`, `document`. They also fill `events.lap_length_m` and `events.scheduled_laps` (RACE-01 or RACE-02) | FIA circuit map |
| `compound_nominations` | `event_id` | `hard`, `medium`, `soft` (C1–C5), `document`. From the FIA "Pirelli Preview"; roles by Pirelli's convention (hardest = Hard); public from the first version that names them (D-035). They also fill `stints.compound`. Mandatory race specifications: not known yet. Your own nominations go in `user_compound_nominations` | FIA documents |
| `tyre_sets` | – | – | Stage 4 |

Audit tables, not served by `DataView` (D-027), read with `Snapshot.audit(name)`:
- `crosswalk`: `kind`, `canonical_id`, `source`, `source_id`, `valid_for`, `method`;
- `discrepancies`: `table`, `key`, `field`, `source_a`, `value_a`, `source_b`, `value_b`, `chosen`, `note`;
- `issues`: `table`, `key`, `column`, `value`, `problem`, `action`.

The rules applied when processing the sources are in D-028. Session codes: `FP1`, `FP2`, `FP3`, `SQ`, `S`, `Q`, `R`. Testing sessions stay in the raw cache but are not events.

### 3.1 `available_from`

When the information became public.

| Kind of record | `available_from` |
|---|---|
| `events`, `sessions` (the schedule) | 7 days before the event's first session (assumption A-08) |
| `entries` | The session's scheduled start (A-09) |
| Per-session timing tables (`laps`, `stints`, `pit_stops`, `results`, `qualifying`, `lap_positions`, `positions`, `intervals`, `overtakes`) | The session's `actual_end` (or its scheduled end if it has no data), plus a publishing lag (`--lag-hours`, default 0) |
| Timestamped feeds (`race_control`, `weather`) | The record's own timestamp |
| `grids`, `penalties`, `circuits` | The FIA document's publication time on fia.com (Paris local time converted to UTC, D-031); the computed grid takes its official grid's time |
| Regulation entries | `effective_from` |
| User-supplied files | Declared in the mapping file; required, no default (Stage 2b) |

### 3.2 `DataView` and snapshots

```python
def build_snapshot(data_dir, season, *, lag_hours=0.0, raw_root=None) -> Snapshot: ...   # data.snapshot
def latest_snapshot(data_dir, season) -> Snapshot: ...
def list_snapshots(data_dir, season) -> list[Snapshot]: ...

class Snapshot:                      # path, manifest, snapshot_id; audit(name) for the audit tables
    ...

class DataView:                      # data.asof
    def __init__(self, snapshot: Snapshot, as_of: datetime, *, exclude_events=()): ...   # as_of time-zone aware
    def table(self, name, *, event_id=None, session_id=None) -> pandas.DataFrame: ...
    def pre_start_notices(self, event_id) -> pandas.DataFrame: ...     # P-007
```

- `table` returns only rows with `available_from <= as_of`.
- `exclude_events` (Stage 3, D-037) hides whole events. Their rows are dropped from every table except `events` and `sessions`, and naming one of them by event or session id raises `LeakageError`. Backtests pass the holdout here.
- Naming a session whose rows exist but are all later than `as_of` raises `LeakageError`. In a backtest `as_of` is the race start, so asking for that race's laps, stints, pit stops, results, lap positions, positions, intervals or overtakes raises. A test proves this on invented data and on the real São Paulo 2026 race.
- Race control and weather are filtered by their own timestamps. `pre_start_notices` returns the race session's messages dated before `race_start`.
- Masking: `sessions.actual_start`, `actual_end` and `has_data` and `events.completed` read as missing until the session (for events, the race) has ended by `as_of`.
- Only `data.snapshot` reads processed files; a test scans the package for it.
- Snapshot folder: `<data dir>/processed/snapshots/<season>/<snapshot_id>/`. It holds `manifest.json` (content hash, raw-input count and hash, code version, table row counts, holdout rounds), `raw_inputs.txt` (every raw entry read, with its SHA-256) and one Parquet file per table. Rebuilding from the same raw cache gives the same content hash.

CLI (Stage 2a):
- `f1sim event list [--season]` and `f1sim event show <event_id>`;
- `f1sim data snapshot [--season] [--lag-hours]`;
- `f1sim data fetch <event_id> [--offline]`: refreshes the calendars, downloads whatever that event lacks, then builds a snapshot;
- `f1sim data status [--season]`.

### 3.3 Raw cache and the season freeze (implemented in Stage 1b: `f1sim/data/`)

The raw cache sits below everything in this section. It holds the responses exactly as received, and the snapshots of Stage 2 are built from it.

```python
class RawCache:                                   # data.raw_cache; root = <data dir>/raw
    def path_for(self, source: str, url: str) -> Path: ...     # raw/<source>/<URL path>/<sorted query>.json.gz
    def has(self, source, url) -> bool: ...
    def put(self, source, url, response: Response, retrieved_at, *, versioned=False) -> CacheEntry: ...
    def meta(self, source, url) -> CacheEntry: ...
    def latest(self, source, url) -> CacheEntry | None: ...    # newest versioned retrieval
    def read_entry(self, entry) -> bytes: ...                  # re-checks size and SHA-256
    def verify(self, source=None) -> tuple[int, list[str]]: ...

@dataclass(frozen=True)
class CacheEntry: source; url; retrieved_at; http_status; bytes; sha256; path

class PoliteFetcher:                              # data.http; one per source
    def __init__(self, source, transport, *, min_interval_s, max_attempts=5, backoff_s=10.0, ...): ...
    def get(self, url) -> Response: ...           # spacing, HTTP 429 with Retry-After, retries; else SourceError

def run_freeze(data_dir, season, *, sources=("openf1", "jolpica"), offline=False, dry_run=False,
               min_age_hours=24.0, now=None, transport_factory=requests_transport, ...) -> FreezeReport: ...
```

- **Storage.** Each entry is a gzip body plus a `.meta.json` sidecar: URL, `retrieved_at`, `http_status`, `bytes`, `sha256` of the uncompressed body, and any rate-limit headers. Both are written under a temporary name and renamed, so an interrupted write never looks complete.
- **Immutability.** An entry is never overwritten. Calendars are `versioned`: every retrieval is kept, with the time in its name.
- **What is cached.** Status 200 always. OpenF1's HTTP 404 "No results found" is cached too and counted as "no data". Anything else is a failure and is retried on the next run.
- **Plans.** `data.sources.openf1.plan(meetings, sessions, now, min_age)` and `data.sources.jolpica.plan(calendar, now, min_age)` return `PlannedRequest(source, url, label, kind, paged)`. Endpoints and spacing are in each module's docstring.
- **Index.** Each run writes `raw/freeze/<season>-<UTC>-<mode>.json`, listing every entry with its hash, and a content hash over that list.
- **FIA (Stage 2c, `data.sources.fia`).** A third source. It plans from the cached OpenF1 and Jolpica calendars, so it runs after them.
  - Per completed event it fetches the documents page (a dated version, refreshed only if the cached one predates the event's end) and the PDFs of the Final Starting Grid, the Final Sprint Starting Grid and every circuit-map version.
  - 10.5 s between requests (fia.com `robots.txt`).
  - `parse_event_page`, `parse_starting_grid`, `parse_circuit_map` and `parse_published` (Paris local time to UTC) are pure functions of their text.
  - Extracted PDF text is cached in `<data dir>/cache/pdf_text/` by the PDF's SHA-256 (D-033).
- **Offline.** No transport is ever created.
- **CLI.** `f1sim data freeze [--season] [--source all|openf1|jolpica|fia] [--offline] [--dry-run] [--min-age-hours] [--data-dir]` and `f1sim data verify [--source] [--data-dir]`.

## 4. Files people edit

### 4.1 Regulations: `f1sim/config/regulations/<season>/<group>.yaml` (implemented: `f1sim/config/regulations_loader.py`)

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

Checked against the FIA text (Stage 2d, `f1sim/config/regulation_check.py`, D-034): `check(texts, season) -> list[CheckRow]`, with each row's status `match`, `tracked change`, `not found` or `MISMATCH`, and `cached_issue_texts(raw_root, season)`. CLI `f1sim data check-regulations [--season]` exits with code 3 on any mismatch. The issue PDFs come with `f1sim data freeze --source fia`.

`load_regulations(season, on_date, event_id=None, *, directory=None) -> RegulationSet`. It has `params` (each rule as a `Param` named `reg.<name>`, value converted to SI units, layer `default`), `issues_in_force` (the issue of each section in force on the date, from `issues.yaml`, assumption A-01) and `issues_read` (the issues the values were read from). Exactly one version must be in force on `on_date`; none raises `RegulationLookupError`. Overlapping versions are refused when the files are loaded (`ConfigError`). A version may carry a `note`. Stage 1 files: `points.yaml`, `race.yaml`, `tyres.yaml`, `energy.yaml`, `issues.yaml`.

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

**Implemented in Stage 2b** (`f1sim/data/datasets.py`, `importer.py`; D-030):

```python
def load_mapping(path) -> Mapping: ...       # ConfigError for a bad mapping (unknown dataset, field or unit; no available_from; ...)
def import_file(path, mapping, *, known_events=None, known_drivers=None) -> ImportResult: ...
@dataclass
class ImportResult: dataset; accepted; rows_read; problems: list[ImportProblem]; frame; ignored_columns; file_sha256
@dataclass(frozen=True)
class ImportProblem: row; column; value; rule    # row 1 = first data row; None = whole-file problem
def store_import(data_dir, source, mapping, result) -> Path: ...   # data/imports/<dataset>/<import_id>/
def accepted_tables(data_dir) -> dict[str, DataFrame]: ...         # user_<dataset> tables for the snapshot
```

- **Datasets:** `laps`, `stints`, `pit_stops`, `weather_forecast`, `tyre_sets`, `compound_nominations`, `bookmaker_odds`, `grid`. Their fields, internal units, ranges and keys are in `datasets.py`, with templates in `templates/`.
- **Mapping keys:** `dataset`, `file_format`, `available_from` (required, with a time zone), `status` (`measured`, `estimated` or `assumed`), `timezone`, `columns` (each with `field` and optionally `units` and `values`), `sheet` (XLSX), `missing_values`. `origin`, if given, must be `user_supplied`. `0` may not be a missing-value marker.
- **Snapshots** carry accepted imports as `user_<dataset>` tables. They have the dataset's fields (plus `session_id` where the dataset has `session_code`), `import_id`, and the provenance columns with `source` = `user:<file name>` and `available_from` as declared. The key is the dataset key plus `import_id`.
- **CLI:** `f1sim data import <file> --mapping <mapping>` (exit code 3 with a report when rejected) and `f1sim data imports`.

## 5. Engine (implemented in its Stage 1 form: `f1sim/models/race.py`, `f1sim/engine/`)

```python
def simulate_race(config: RaceConfig) -> RaceResult: ...
```

Pure: no file, network or clock access, no global state, no printing. The same `RaceConfig` always gives the same `RaceResult`. The engine may import only the standard library, `numpy`, `f1sim.models`, `f1sim.engine` and `f1sim.errors` (a test scans for this).

### 5.1 `RaceConfig` (frozen; arrays copied and read-only; `n` cars, `k` compounds)

Validated on construction (`ConfigError`): shapes, finite values, grid a permutation of 1…n, `car_ids` sorted and unique, stop laps strictly increasing and at most `n_laps − 1`, enough fuel for the distance.

| Field | Content | Status |
|---|---|---|
| `event_id`, `n_laps`, `lap_length_m`, `master_seed`, `simulation_index` | | implemented |
| `cars` | `car_ids` (car_index order), `team_index`, `grid_position`, `start_offset_s` (grid slot × slot gap) | implemented; `pit_lane_start` Stage 2 |
| `pace` | `reference_lap_s`, `sector_fraction` (3), `car_offset_s`, `driver_offset_s`, `lap_noise_sd_s` (n each) | implemented at lap level; per segment and segment type, Stage 4 |
| `tyres` | `compounds` (roles), `is_dry` (k), `offset_s` (n × k), `deg_s_per_lap` (n × k, linear) | implemented; warm-up, other curves and tyre sets, Stage 4 |
| `fuel` | `start_kg`, `burn_kg_per_lap`, `time_per_kg_s` (n each) | implemented |
| `pit` | `lane_loss_s`, `stationary_s` (n, the median), `stationary_log_sd`, `delay_prob`, `delay_s` (delays to draw from), `queue_buffer_s` (None: no double-stack queue). The defaults give the fixed stationary time | implemented; distribution and queue Stage 5b (D-052), Safety Car and VSC savings Stage 5a |
| `traffic` | `min_gap_s`, `overtake_p_max`, `overtake_steepness_per_s`, `overtake_threshold_s` (one logistic attempt per lap) | implemented; per-zone battles, attack and defence terms, Stage 5 |
| `rules` | `points` (full-distance table), `classification_share`, `dry_specs_required` | implemented; reduced-distance points and penalties, Stage 5 |
| `plans` | One `CarPlan(start_compound, start_tyre_age_laps, stops=((lap, compound), …))` per car: the base plan | implemented |
| `policy` | `PolicyConfig`: `sc_min_stint_laps`, `vsc_window_laps` (None: rule off); `late_laps_left`, `late_min_age`, `late_compound` (−1: off); `red_flag_change`; `min_stint_laps`; `hold_position`. None: plans are followed exactly | implemented, Stage 5c (D-053); undercut cover and `swap_if_faster` later |
| `car_policies` | One `PolicyConfig` or None per car; an entry replaces `policy` for that car (`RaceConfig.policy_of(car)`). Team orders stay race-wide. None: every car runs `policy` | implemented, Stage 6a (D-056) |
| `energy` | `EnergyConfig` (D-048) | implemented, Stage 4c |
| `incidents` | `IncidentConfig`: `hazard_per_lap`, `lap1_hazard`, `dns_prob` (n each); `p_sc/p_vsc/p_red_given_retirement`; `rate_sc/rate_vsc/rate_red` per race; `sc_laps`, `vsc_laps` (durations to draw from); `sc_ratio`, `vsc_ratio`, `sc_catchup_ratio` (≤ `sc_ratio`); `sc_queue_gap_s`, `restart_gap_s`, `pit_bypass_s`; `forced` ((kind, first lap, laps) with kind SC, VSC or RED). None: no incidents, exactly the Stage 4c engine | implemented, Stage 5a (D-050) |
| `weather` | `WeatherConfig` (D-055): `rain_prob` (L), `persistence`, `wet_rates`, `dry_rate`, `start_wetness` (values drawn per race); `family` per compound (0 slick, 1 intermediate, 2 wet; exactly the dry compounds are slicks); `family_compound`; `penalty_base_s`, `penalty_slope_s` (per family); `switch_margin_s`, `switch_margin_sd_s`; `lgc_wetness`; `hazard_factor`; `forced_rain` ((first lap, laps)). None: a dry race, exactly the Stage 5c engine | implemented, Stage 5d |

Stage 1 lap time: `reference + car + driver + compound offset + deg × tyre age + time_per_kg × fuel + noise_sd × z`, plus pit-lane loss and stationary time on the lap a car pits, plus traffic. A stop on lap `l` puts the car on a new set (age 0) from lap `l + 1`.

### 5.2 `RaceResult`

| Field | Content |
|---|---|
| `classification` | Per car: `position` (NaN if not classified), `classified`, `finish_status` (`FINISHED`, `LAPPED`, `NOT_CLASSIFIED`, `DSQ`, `RETIRED`, `DNS`), `laps_completed` (0 for a non-starter), `total_time_s` (start signal to last crossing; NaN with no lap), `time_penalties_s`, `points`. A retired car is classified when it covered the required share of the winner's laps |
| `laps` (`LapTable`, n × L) | `completed`, `lap_time_s`, `sector_time_s` (n × L × 3), `cumulative_time_s`, `position` (order at the line on that lap), `gap_to_leader_s`, `compound`, `tyre_age_laps`, `fuel_kg`, `pit_in`, `pit_out`, `in_traffic`. Laps a car did not complete are NaN (False for flags). `soc_mj` and the SC, VSC, red-flag, Overtake and low-grip flags arrive with their models. With weather, `compound` may be an intermediate or wet compound |
| `attribution` | n × L per component (with weather, `tyre_compound` includes the wet-track penalty of the car's tyre family, D-055): `reference`, `car`, `driver`, `tyre_compound`, `tyre_degradation`, `fuel`, `energy` (4c), `noise`, `traffic`, `neutralisation` (5a), `pit_lane`, `pit_stationary`. They sum exactly to the lap time. The other designed components (`track_evolution`, `pit_queue`, `weather`, `error`) arrive with their models |
| `events` | Ordered `RaceEvent(lap, race_time_s, kind, car_index, other_car_index, detail)`. Kinds: `START`, `PIT_STOP`, `OVERTAKE`, `TYRE_RULE_BREACH`, `FINISH`; from Stage 5a `DNS`, `RETIREMENT`, `SC_START`, `SC_END`, `VSC_START`, `VSC_END`, `RED_FLAG`; from Stage 5c `TYRE_CHANGE` (a red-flag change); from Stage 5d `RAIN_START`, `RAIN_END`, `LOW_GRIP_ON`, `LOW_GRIP_OFF` (detail: the wetness) |
| `track_status` | (L,) per lap: `GREEN`, `SAFETY_CAR`, `VSC`, `RED_FLAG` (0 to 3). None when incidents are not modelled; included in `result_hash` when present (5a) |
| `wetness`, `rain` | (L,) track wetness at the start of each lap, and whether it rained on it. None without weather; included in `result_hash` when present (5d). Not stored in experiments (the events carry rain and Low Grip) |
| `integrity` | One `CheckOutcome(check, status, message)` per check; status `passed`, `failed` or `not_applicable` |

`result_hash(result)` (in `models/race.py`): SHA-256 over a canonical byte form of everything above except `integrity`.

Chequered flag: shown when the leader completes `n_laps`. Every other car takes it the next time it crosses the line and stops racing then; a car that has taken the flag never interacts with one still running.

### 5.3 Integrity checks, run after every race (implemented: `f1sim/engine/integrity.py`)

1. Classified positions are 1…k with no gaps or repeats.
2. Order agrees with laps completed, then total time including penalties.
3. Each car's completed laps are 1…c with no gaps; lap times exist exactly for those laps; positions at the line on each lap are 1…m. A non-starter has 0 laps; a car that stopped may have 0.
4. The leader completed `n_laps`; every other car started its last lap before the flag and finished it at or after the flag. A car that stopped did so before the flag. Not applicable when every car stopped.
5. Cumulative time equals the sum of lap times plus start offset.
6. Lap time equals the sum of sector times; components in `attribution` sum to the lap time; traffic never gains time.
7. Tyre age rises by one per lap and resets at a tyre change; compound changes only at a stop. With a policy (Stage 5c), a stop may come at another lap or fit the late compound, and a red flag may reset the tyres; without one, each stop must match the plan. With weather (Stage 5d), a stop may fit any compound, a car may start on another family on a new set, and a red flag may change the tyres.
8. Fuel never rises or goes negative. State of charge and Recharge: from Stage 4 (the check's message says so).
9. Every classified car in a dry race has used the required dry specifications; a car that has not carries a `TYRE_RULE_BREACH` event and is `DSQ`. A car that used intermediates or wets is exempt (B6.3.6; fixed in Stage 5d).
10. Points sum to the table's total for the classified positions.
11. Under a Safety Car or VSC nobody passes: among cars that neither pitted nor stopped across two laps, the order at the line on a neutralised lap is the order on the lap before (Stage 5a; not applicable without incidents).

A failed check raises `IntegrityError` in tests (`engine.integrity.raise_on_failure`) and is recorded and counted in normal runs (`--strict-integrity` makes the command exit with code 6).

## 6. Experiments (implemented: `f1sim/models/seeding.py`, `f1sim/experiments/`)

### 6.1 Random-number addresses

`models.seeding.generator(master_seed, simulation_index, purpose, car_index)` = `numpy.random.Generator(PCG64(SeedSequence(master_seed, spawn_key=(simulation_index, purpose, car_index))))`.

`purpose` is an append-only list of integers: 0 parameter draw, 1 lap noise, 2 tyre variation, 3 pit stop, 4 reliability, 5 driver error, 6 incident, 7 start, 8 overtake, 9 rival policy, 10 weather, 11 safety car. Race-level purposes use `car_index = 65535`. Existing numbers are never reused or renumbered (a test fixes them). Stage 1 uses 0, 1 and 8.

Parameter draws (D-022): one stream per parameter, `SeedSequence(master_seed, spawn_key=(simulation_index, 0, 65535, name_key))`, where `name_key` is the first 8 bytes of the SHA-256 of the parameter's name. `parameter_deviates(names, master_seed, simulation_index) -> dict[name, deviate]`.

### 6.2 `manifest.json`

```json
{
  "schema_version": 1,
  "experiment_id": "...", "name": "...", "kind": "named",
  "created": "2026-11-11T11:26:49Z",
  "event_id": "...", "event_name": "...", "model_version": "stage1-skeleton", "estimation_model": null,
  "config_hash": "...", "params_hash": "...", "template_hash": "...",
  "regulation_versions": {"A": 3, "B": 9, "C": 21, "F": 11},
  "regulation_issues_read": {"A": [3], "B": [9], "C": [16, 17]},
  "data_snapshot_id": "...",
  "code_version": "git:<commit>", "code_dirty": true,
  "master_seed": 0, "n_simulations": 0, "workers": 0, "sample_parameter_uncertainty": true,
  "scenario": "...", "grid_kind": "synthetic",
  "primary": {"team_id": "ferrari", "driver_ids": ["leclerc", "hamilton"], "car_ids": ["..."]},
  "strategies": {"<car_id>": "<strategy_id>"},
  "synthetic": true,
  "share_params_estimated_or_assumed": 0.0, "param_status_counts": {"measured": 0}, "n_params": 0,
  "integrity": {"races": 0, "races_with_failures": 0, "failed_checks": 0},
  "platform": {"python": "...", "numpy": "...", "pandas": "...", "pyarrow": "...", "os": "...", "machine": "..."},
  "tables": ["..."],
  "timings_s": {"resolve": 0.0, "simulate": 0.0, "tabulate": 0.0, "store": 0.0}
}
```

The values show the format only. `config_hash` covers the template, the parameter hash, the master seed, the simulation count, the sampling switch and the model version, but not the worker count. `model_version` is the engine's label; `estimation_model` (schema 4, D-059) names the model that made the parameters, such as `v7b`, and is null for the demo.

### 6.3 Stored files (one folder per experiment: `<data dir>/experiments/<experiment_id>/`)

- `manifest.json`.
- `inputs.json`: the template, all three parameter layers and the resolved set.
- Parquet tables:
  - `simulations`: `sim`, `result_hash`, `integrity_failed`, `failed_checks`;
  - `classification`: `sim`, `car_index`, `position` as nullable Int16, …;
  - `laps`: `sim`, `car_index`, `lap`, times, `s1_s` to `s3_s`, position, gap, compound, tyre age, fuel and flags, for completed laps only. Since schema 4 (D-059), `s1_s` to `s3_s` and `gap_to_leader_s` are not stored; `read_table` restores them exactly;
  - `stints` and `pit_stops`;
  - `events`, with a nullable `car_index`;
  - `attribution`: primary cars only;
  - `params`: the resolved set;
  - `entries`: car index, identifiers and grid slot.

The data folder is `$F1SIM_DATA_DIR`, or `.\data` by default (git-ignored). Optimiser runs store summaries only (section 6.5).

### 6.4 Functions

```python
@dataclass(frozen=True)
class RunSpec:                      # experiments.runner
    template: RaceTemplate; params: ResolvedParameterSet
    master_seed: int; n_simulations: int; sample_parameter_uncertainty: bool = True

def simulate_one(spec: RunSpec, simulation_index: int) -> RaceResult: ...
def run_simulations(spec: RunSpec, *, workers: int = 1, detail: bool = True) -> dict[str, dict[str, np.ndarray]]: ...
def run_experiment(template, layers: LayeredParameters, *, n_simulations, master_seed, workers=1, name="experiment",
                   store_root: Path | None = None, sample_parameter_uncertainty=True,
                   regulation_versions=None, regulation_issues_read=None, detail=True) -> ExperimentResult: ...
def load_spec(path) -> RunSpec: ...                     # checks the stored hashes against the manifest
def reproduce_race(manifest_path: Path, simulation_index: int) -> RaceResult: ...
def result_hash(result: RaceResult) -> str: ...         # models.race
def build_race_config(template, values: EngineValues, master_seed, simulation_index) -> RaceConfig: ...  # experiments.assemble
```

`RaceTemplate` (`models/template.py`) holds:
- the event identity and `race_start`;
- `n_laps`;
- the entries, sorted by `car_id`;
- the grid and `grid_kind`;
- the compounds;
- one `StrategySpec` per entry: a list of stints, each with a `compound` and an `end_lap`;
- the primary team and drivers;
- `synthetic` and `dataset_id`.

It round-trips through JSON.

### 6.5 Stored optimiser runs (`<data dir>/optimisations/<UTC timestamp>-<event>-<hash>/`; `f1sim/strategy/records.py`, D-057, D-058)

- `manifest.json` (schema 1, `kind: optimisation`): the event, snapshot, engine, model and code versions; `params_hash` and `template_hash` per set of tyre costs; settings, objective, mode; `master_seed`, `final_seed`, `n_simulations`; each finalist's origin, plans and rules per car; the best per set of tyre costs; platform and timings.
- `screening.parquet`, one row per plan, round and set of tyre costs: `tyres`, `round`, `phase`, `plan_1`, `rules_1`, `plan_2`, `rules_2` (in the order of `primary_car_ids`), `simulations`, `mean`, `difference`, `low`, `high`, `outcome` (kept, dropped or cut).
- `final.parquet`, one row per finalist, simulation, car and set of tyre costs: `tyres`, `strategy`, `sim`, `car_id`, `position` (nullable), `points`, `status`, `stops`, `pit_s`, `tyre_s`, `traffic_s`, `neutral_s`.
- `report.md`: the report as printed.

`Record.evaluation(tyres)` gives the final evaluation back, so its statistics come from the report's own code (Stage 7b); which races were neutralised is not stored. `config_hash` covers everything that determines the results, but not the worker count. No lap is stored: `rebuild(record, data_dir, tyres)` builds the inputs from the snapshot the run names and refuses if their hashes differ; `reproduce(record, env, strategy, sim)` runs the race and checks it against its `final` rows.

## 7. Other module interfaces

| Module | Public functions |
|---|---|
| `data.sources.*` | `fetch_event(event_id, cache) -> RawBundle`; each adapter only downloads and caches raw responses. Stage 1b built the season-level planners and the shared raw cache (section 3.3); per-event fetching is Stage 2 |
| `data.snapshot` | Implemented, season-wide (section 3.2) |
| `data.grid` | `computed_grid(qualifying, penalties, rules) -> Grid`; `reconcile(official, computed) -> list[GridDifference]`. Stage 8c: `start_order(rows, qualifying) -> list[driver_id]`, the slots, then pit-lane starters in qualifying order; `moved(order, moves)`, the order with some cars moved |
| `cli.grid_commands` | **Implemented (Stage 8c, D-068).** `apply_grid(template, text, view) -> RaceTemplate` for `--grid official`, `computed`, `user` or moves such as `LEC=1,HAM=5`; it changes only `grid` and `grid_kind` |
| `estimation.resolve` | `resolve_parameters(view: DataView, event_id, mode: "strict" \| "best_effort", overrides) -> ResolvedParameterSet`; in strict mode raises `MissingDataError` listing each gap and how to fill it |
| `estimation.<topic>` | `estimate_<topic>(view, event_id, …) -> list[Param]`, each with uncertainty, sample size and evidence |
| `strategy.optimiser` | Built in Stage 6b (below) |
| `strategy.compare` | Built in Stage 6a as `strategy.evaluate` (below) |
| `reporting.stats` | `aggregate(experiment) -> AggregateStats` with confidence intervals |
| `estimation.prerace` | **Implemented (Stage 3).** `read_prerace(view, event_id) -> PreRace`: the starters from the official grid, with pit-lane starters behind it; teams; best qualifying laps; practice long-run pace; notes. Missing values are NaN, never 0 |
| `estimation.v0` | **Implemented (Stage 3).** `build_inputs(view, prerace, settings) -> V0Inputs(template, layers, regulations, notes)`: model v0 (D-038). Assumed values are in `config/model_v0.yaml` |
| `validation.backtest` | **Implemented (Stage 3).** `run_backtest(snapshot, settings, *, n_simulations, master_seed, workers, events, bootstrap, confidence, view_factory, store_root, progress) -> BacktestResult(backtest_id, manifest, races, summary, paired, path)`. Each race is predicted from `view_factory(snapshot, race_start, exclude_events=holdout)` only, and scored through a separate view. A holdout event raises `LeakageError` (D-037) |
| `validation.metrics` | **Implemented (Stage 3).** `Forecast(predictor, driver_ids, counts, samples, order_score)`, `Outcome(...)`, `race_metrics(forecast, outcome, n_points) -> dict`, `bootstrap_mean`, `bootstrap_paired` (whole races resampled), `spearman`, `kendall`, `ranked_probability_score`; numpy only (D-039) |
| `validation.baselines` | **Implemented (Stage 3).** `baseline_ranks(name, prerace)` for `grid`, `qualifying_pace` and `long_run_pace`; `fit_order_model(history, cache) -> OrderModel(sigma, p_retire, ...)`; `order_forecast(...) -> Forecast` (D-040) |
| `estimation.laps` | **Implemented (Stage 4a).** `representative_laps(session_id, laps, stints, race_control, *, race, settings) -> RepresentativeLaps(laps, removed, total)`: the nine named filters of D-043, each counted; adds the stint's C-number and `tyre_age` |
| `estimation.racepace` | **Implemented (Stage 4a).** `fit_race(session_id, laps, driver_team, *, form, cross_validate) -> RaceFit`; `cross_validate_form(laps, form) -> (mse, se)`; `select_form(cvs) -> (form, pooled)` (D-044) |
| `estimation.history` | **Implemented (Stage 4a).** `race_facts(view, event_id) -> RaceFacts` (qualifying, nominations, representative laps, fits); `FactsCache`; `quali_fractions`; `valid_quali` (the 107% rule) |
| `estimation.v1` | **Implemented (Stage 4a).** `build_inputs_v1(view, prerace, settings, history, *, variant) -> V1Inputs(template, layers, regulations, notes, prediction)`; the variants are in `VARIANTS` (D-045); the pieces are separate functions: `pace_corrections`, `pace_sd`, `role_offsets`, `deg_curves`, `trend_fraction`, `reference_ratio`, `lap_noise`, `best_plan` |
| `models.tyre_curves` | **Implemented (Stage 4a).** `FORMS`, `curve_value(age, form, coefs)`, `n_coefficients(form)`; numpy only, shared by estimation and assembly |
| Engine degradation table | **Implemented (Stage 4a).** `TyreConfig.deg_table_s` (cars x compounds x ages), optional. When it is given, degradation is a table lookup (ages past the end use the last column); otherwise linear as before. `experiments.assemble` builds it from `tyre.<ROLE>.deg_form` and `tyre.<ROLE>.deg_coefs` x `tyre.deg_multiplier.<team>` |
| `validation.components` | **Implemented (Stage 4a).** `component_metrics(config, template, race_facts) -> dict` (D-046) |
| Engine energy | **Implemented (Stage 4c).**
- `RaceConfig.energy: EnergyConfig | None`, with soc window, start SoC, Recharge limit, Overtake extra allowance, neutral recharge, `mode_delta_mj` and `mode_time_s` (cars × save/neutral/attack), detection gap and pass bonus.
- `CarPlan.energy_modes`: one mode per stint (`SAVE`, `NEUTRAL`, `ATTACK` = −1, 0, 1); empty means neutral throughout.
- `LapTable` gains `soc_mj`, `recharge_mj`, `energy_mode` and `overtake`, and `ATTRIBUTION_COMPONENTS` gains `energy`.
- Parameters: `energy.*` and `overtake.detection_gap_s` and `overtake.pass_bonus` (`config/energy_model.yaml`), with `reg.es_soc_window`, `reg.recharge_limit_base` and `reg.recharge_extra_overtake`.
- Experiment schema 2: `laps.soc_mj`, `laps.energy_mode`, `laps.overtake` and `attribution.energy`; schema 1 reads with them missing (D-048) |
| Engine incidents | **Implemented (Stage 5a).** `RaceConfig.incidents: IncidentConfig | None` (5.1); `RaceResult.track_status`; random purposes RELIABILITY (per car, non-start and each lap), INCIDENT (per car, kind and duration of a triggered period) and SAFETY_CAR (race level, independent periods), drawn only when incidents are present. Parameters, assembled by `experiments.assemble.incident_config`: `incident.hazard_per_lap.<team>` (drawn, clipped to [0, 1]), `incident.lap1_hazard`, `incident.dns_prob`, `incident.p_given_retirement.<SC|VSC|RED>`, `incident.rate_per_race.<SC|VSC|RED>`, `incident.sc_laps`, `incident.vsc_laps`, `incident.sc_ratio`, `incident.vsc_ratio`, `incident.sc_catchup_ratio`, `incident.sc_queue_gap_s`, `incident.restart_gap_s`, `incident.pit_bypass_s`. Experiment schema 3: `attribution.neutralisation`; schemas 1 and 2 read with it missing. `MODEL_VERSION` `stage5a-incidents` (D-050) |
| `estimation.incidents` | **Implemented (Stage 5a).** `incident_facts(view, event_id) -> IncidentFacts` (starts, non-starts, lap-1 and later retirements by team, car-laps, periods, periods matched to a retirement, lap-time ratios); `neutral_periods(race_control)`; `circuit_factors(view, event_id, kappa) -> (factors, past races)`; `estimate(history, teams, cfg, factors, circuit_races, *, team_hazards, neutralisations) -> IncidentEstimate` |
| `estimation.v2` | **Implemented (Stage 5a).** `build_inputs_v2(view, prerace, settings, history, incident_history, *, config_v1, config, variant) -> V2Inputs` (V1Inputs plus `incidents`); `VARIANTS` v2, v2b, v2c; `load_v2_config()` (`config/model_v2.yaml`); `IncidentFactsCache`; `incident_params` |
| `data.history` | **Implemented (Stage 5a).** `run_history(data_dir, seasons, *, offline, dry_run, limit) -> HistoryReport`; `neutralisation_history(raw_root) -> DataFrame` (one row per 2023–2025 Grand Prix race: circuit_key, sc, vsc, red); `circuit_key_of(raw_root, season, meeting_key)`. CLI: `f1sim data history [--seasons 2023,2024,2025] [--limit N] [--offline] [--dry-run]` (D-051) |
| Engine pit stops | **Implemented (Stage 5b).** `PitConfig` (5.1). Random purpose PIT_STOP per car (normal spread, delay or not, which delay), drawn only when `stationary_log_sd` or `delay_prob` is above 0. A double-stack wait is part of the stop's `pit_stationary` time, so `pit_stops.stationary_s` in a stored experiment includes it. Parameters: `pit.stationary_log_sd`, `pit.delay_prob`, `pit.delay_s`, `pit.queue_buffer_s`, each optional. `MODEL_VERSION` `stage5b-pits` (D-052) |
| `experiments.runner.map_simulations` | **Implemented (Stage 5b).** `map_simulations(specs, fn, *, workers) -> list[list[float]]`: `fn(result)` for every simulation of each spec, in order, through one worker pool; nothing is stored. Same results for any worker count |
| `estimation.pits` | **Implemented (Stage 5b).** `stop_facts(view, event_id) -> StopFacts` (green-flag stops after lap 3: team, stationary, lane time, lap-based lane loss); `circuit_lane_time(view, event_id) -> (median s, stops)` from the 2023–2025 history; `estimate_pits(history, teams, cfg, lane_time, lane_stops, fallback) -> PitEstimate` |
| `estimation.overtaking` | **Implemented (Stage 5b).** `count_swaps(position, pit_in, neutral)`; `observed_passes(view, event_id)`; `simulated_passes(result)`; `PassFacts`; `fit_scale(facts, prior_weight) -> (scale, simulated/real ratio)`; `SCALES` |
| `estimation.v3` | **Implemented (Stage 5b).** `build_inputs_v3(view, prerace, settings, history, incident_history, stop_history, passes, *, config_v1, config_v2, config, variant) -> V3Inputs`; `VARIANTS` v3, v3b, v3c; `load_v3_config()` (`config/model_v3.yaml`); `StopFactsCache`; `PassFactsCache(inputs_for, seed_for, n, workers)`; `pass_facts` |
| Engine policies | **Implemented (Stage 5c).** `RaceConfig.policy` (5.1). Parameters, assembled by `experiments.assemble.policy_config` when `policy.min_stint_laps` is present: `policy.sc_min_stint_laps`, `policy.vsc_window_laps`, `policy.late_laps_left`, `policy.late_min_age`, `policy.late_compound` (a role), `policy.red_flag_change`, `policy.team_orders` (`none` or `hold_position`). Plan menus: `strategy.menu` (plans encoded as `ROLE@lap,…,ROLE`) and `strategy.menu_weight`. Each car draws from its RIVAL_POLICY stream (`sampled_plans`); the template's strategy then only gives the starting tyre age. `MODEL_VERSION` `stage5c-policies` (D-053) |
| `estimation.strategy` | **Implemented (Stage 5c).** `enumerate_plans(n_laps, roles, offset_s, curve_s, stop_loss_s, *, min_stint, max_stops) -> [(cost, plan)]`; `plan_cost`; `encode`, `decode`; `stop_facts(view, event_id) -> StopFacts`; `estimate_variation(facts, spread_prior, other_prior)`; `build_menu(plans, n_laps, spread, p_other, *, min_stint, min_weight)` |
| `estimation.tyre_choice` | **Implemented (D-054).** `plan_choices(view, event_id, neutral_costs, *, min_stint, max_stops) -> PlanChoices` (real plans that count, with the reasons others were left out); `plan_set(n_laps, *, min_stint, max_stops) -> PlanSet` (every legal plan as arrays; `plan(i)`, `index_of(plan)`, `stop_cost(loss_by_lap)`); `fit_choice(choices, prior, *, min_stint, max_stops, offset_prior, free) -> ChoiceFit` (MAP, remembered by its inputs); `plan_probabilities`, `plan_costs(..., planning=True)`; `pooled_offset`. Parameters `PARAMS`: `offset.MEDIUM`, `offset.SOFT`, `wear.HARD`, `wear.MEDIUM`, `wear.SOFT` (fractions), `start.MEDIUM`, `start.SOFT`, `stop_premium` (s), `log_temperature`, `log_severity_sd` |
| `estimation.v5` | **Implemented (D-054).** `build_inputs_v5(view, prerace, settings, history, incident_history, choice_history, *, config_v1, config_v2, config, config_v4, variant) -> V5Inputs` (with `fit`, `lane_loss_s`, `green_stop_loss_s`, `menu_plans`, `menu_mass`); `VARIANTS` v5, v5b, v5c; `load_v5_config()` (`config/model_v5.yaml`); `ChoiceFactsCache`; `choice_prior`; `neutral_costs` |
| `validation.plans` | **Implemented (D-054).** `plan_scores(snapshot, settings, *, events, bootstrap, seed, confidence) -> PlanScores` (per race and set of costs: log-likelihood per car, uniform baseline, cheapest plan, real most common sequence, expected and real stops); `render_plan_scores`. CLI: `f1sim validate plans [--events] [--bootstrap] [--seed] [--markdown]` |
| `estimation.weather` | **Implemented (Stage 5d, D-055).** `prestart_weather(view, event_id) -> PreStartWeather(rain_risk, low_grip, notices)`; `weather_facts(view, event_id) -> WeatherFacts(event_id, n_laps, rain_risk, low_grip_start, rain_in_race)`; `lap_rain_prob(risk, n_laps, persistence)`; `event_probability`; `fit_rain_scale(facts, chain, prior_log_sd) -> (s, races, wet races, risk sum)`; `WeatherFactsCache` |
| `estimation.v6` | **Implemented (Stage 5d).** `build_inputs_v6(view, prerace, settings, history, incident_history, choice_history, weather_history, *, config_v1, config_v2, config_v5, config_v4, config, variant) -> V6Inputs`; `VARIANTS` v6, v6b, v6c; `load_v6_config()` (`config/model_v6.yaml`). The template gains INTERMEDIATE and WET |
| Weather parameters | **Implemented (Stage 5d).** Read by `experiments.assemble.weather_config` when `weather.rain_prob` is present: `weather.rain_prob` (one value or one per lap), `weather.persistence`, `weather.wet_rates`, `weather.dry_rate`, `weather.start_wetness`, `weather.penalty_base_s.<FAMILY>`, `weather.penalty_slope_s.<FAMILY>` (SLICK, INTERMEDIATE, WET), `weather.switch_margin_s`, `weather.switch_margin_sd_s`, `weather.lgc_wetness`, `weather.hazard_factor`, `weather.forced_rain`. `MODEL_VERSION` `stage5d-weather` |
| Scenarios | **Implemented (Stage 5d).** `experiments.scenarios`: `load_scenario(name or path) -> Scenario`; `apply_scenario(layers, scenario) -> (layers, changed names)`: scaled or set values in the override layer, labelled `scenario:<name> (<file>, sha256 …)`; your `--set` overrides win. Built in: `clean`, `normal`, `high_risk` (`config/scenarios/`). CLI: `--scenario` on `simulate` and `params show/diff`; the experiment manifest's `scenario` holds the label |
| `estimation.models` | **Implemented (Stage 6a, D-056).** `ModelBuilder(snapshot, settings, *, master_seed, workers, view_factory, reveal)`: `build(model, event_id)` (any model, walk-forward, from the race-start view), `prefetch(event_id, workers)` (fits the earlier races in parallel; same facts, 6b), `check_event` (refuses incomplete races, and holdout races not in `reveal`), `view_at`, `prerace`, `earlier`, `config_record`; `MODELS`; `CURRENT_MODEL` (`v7b`, D-064); `race_seed`; `holdout_event_ids`; `holdout_races`; `opened_races(snapshot)`, what the commands pass as `reveal` (D-069). The backtest uses it |
| `strategy.files` | **Implemented (Stage 6a).** `load_strategy(path) -> Strategy(name, description, event, cars, path, sha256)`; `parse_stints`; `validate(strategy, template, *, dry_specs_required, view) -> Validation(errors, warnings)`; `apply_to(strategy, template, layers) -> (template, layers)`; `strategy_yaml`. File format in the module docstring |
| `strategy.evaluate` | **Implemented (Stage 6a).** `evaluate(template, layers, strategies (None: the model's plan), *, n_simulations, master_seed, workers, confidence) -> Evaluation`; `Evaluation.objectives(s)`, `.paired(s, ref)`, `.variance_reduction(s, ref)`, `.explanation(s, ref)`; `summarise(cars, result)` per simulation |
| `strategy.report` | **Implemented (Stage 6a, 6b).** `render(evaluation, header) -> Markdown`; `render_optimisation(optimisation, header) -> Markdown` |
| `strategy.environment` | **Implemented (Stage 6b, D-057).** `build_environments(builder, event_id, tyres=("lap_time", "plan_choice")) -> {tyres: Environment(tyres, template, layers, inputs, rules, reference)}`: the race strategies are scored in |
| `strategy.pool` | **Implemented (Stage 6b).** `Plan(stints, rules, start_age, energy)`, one car's strategy; a candidate is one `Plan` per primary car. `RacePool({name: (template, params)}, workers).run(name, seed, candidates, start, stop) -> (data, neutralised)`: the races `strategy.evaluate` runs, with each simulation's draws shared between candidates. `candidate_of`, `plan_of`, `evaluate_candidates` |
| `strategy.optimiser` | **Implemented (Stage 6b).** `optimise(environments, *, master_seed, n_simulations, workers, weights, mode, manual, settings, dry_specs_required, sets, confidence, progress) -> Optimisation`: `candidates`, `evaluations` per set of tyre costs, `found`, `rounds`, `probe`; `best(tyres)`, `regret(name)`, `robust()`, `front(tyres)`. `load_settings()` (`config/optimiser.yaml`); `parse_objective`; `as_strategy`. `tested`: every plan of every round. Stored by `strategy.records` (section 6.5) |
| `cli.inputs` | **Implemented (Stage 7a, D-058).** `load_inputs(args, *, workers, seed) -> RunInputs(settings, template, layers, regulations, name, describe)` for `simulate` and `params`: the demo, or a completed non-holdout race. `on_strategy_race(env, strategy)`: one strategy's race as an experiment's inputs |
| `reporting.race` | **Implemented (Stage 7a).** `from_experiment(folder, sim) -> RaceView` (run again and checked, or read from the tables of an older engine); `frames_of(result)`; `pick(classification, entries, cars, best, median or worst)`; `RaceView.stints(car)`; `time_split(view, car, against) -> TimeSplit`; `CAUSES`; `render_race(...) -> Markdown` |
| `reporting.aggregate`, `history`, `stats` | **Implemented (Stage 7a).** `render_aggregate(folder, confidence)`; `render_comparison(folders, confidence)`, `why_not_paired`, `difference`; `wilson`, `mean_interval`, `quantile_interval`, `driver_stats`, `team_stats` |
| `reporting.style`, `charts` | **Implemented (Stage 7b, D-060).** `page(title, reading, header, *, synthetic, height, ...) -> (Figure, axes)`; `save(figure, path, title, header)` (PNG or SVG); `finish`, `finish_all`, `positions`, `gaps`, `stints`, `strategies`, `calibration`, `segment_map`, each returning a matplotlib `Figure`; `finish_table`; `neutral_bands(view)` |
| `reporting.export` | **Implemented (Stage 7b).** `Package(record, title, synthetic, header, tables, report, charts)`; `write(package, folder, formats, tables=None) -> (files, tables left out)`; `FORMATS` csv, xlsx, json, parquet, md, png, svg. JSON: `{record, table, facts, banner?, columns, rows}` |
| `validation.calibration` | **Implemented (Stage 7b).** `forecast_events(forecasts, outcomes)`: a row per race, car and event with its probability and whether it happened; `reliability(forecasts, outcomes, confidence)`: `event`, `from`, `to`, `forecasts`, `forecast`, `happened`, `low`, `high` |
| `validation.holdout` | **Implemented (Stage 8b, D-065).** `check(snapshot, settings, protocol, races, workers=)`: builds and runs each holdout race and returns nothing about it; `evaluate(...)`: the one evaluation, through `run_backtest(..., reveal=races)`; `against_reference(holdout, reference, predictor, metrics, protocol, confidence)`. `ModelBuilder(..., reveal=races)` lets those races be built, each hidden from the others. CLI: `f1sim validate holdout [--final]` |
| `estimation.v7` | **Implemented (Stage 8a, D-062, D-064).** `with_pace_errors(base, history, *, config_v1, config, variant) -> V5Inputs`: the inputs of `BASE[variant]` with another spread of the pace errors; `VARIANTS` v7, v7b, v7c, v7d. `strategy.environment.build_environments(builder, event_id, tyres, models=None)`: `models` names other models than `MODEL_OF`, for stored runs |
| `validation.sensitivity` | **Implemented (Stage 8a).** `analyse(arms, steps, n_simulations=, master_seed=, workers=, confidence=, only=None) -> Sensitivity`; an arm is `(template, layers)`, and two arms make the outcome the first one's gain over the second. `Sensitivity.table()`: `parameter`, `status`, `value`, `step`, `step_from_data`, then `down` and `up` with `_low`, `_high`, `_place` and `_races`, `largest`, `matters`. `load_steps(path)` reads `config/sensitivity.yaml` |
| Sensitivity CLI | **Implemented (Stage 8a).** `f1sim sensitivity (--demo or --event ID) [--strategy FILE] [--model M] [--tyres] [--set NAME=VALUE] [--scenario] [-n 1000] [--seed] [--workers] [--only TEXT] [--steps FILE.yaml] [--top 15] [--out FILE.md] [--csv FILE.csv] [--plot FILE]` |
| `app.pool` | **Implemented (Stage 9a, D-070).** `Simulator(workers)`, a context manager: `start(spec, first, last) -> jobs`; `finish(jobs, stop) -> Runs`, or None once `stop()` is true. `Runs`: `position` (NaN = not classified) and `points`, a row per simulated race and a column per car |
| `app.races` | **Implemented (Stage 9a).** `prepare(snapshot, folder, sim, *, workers, say, only) -> {event_id: Race}` in calendar order; `Race(page, template, params, normal)`. One file per race, `<data dir>/cache/app/<event_id>.json`, with a `key` over everything that can change it; `SEED` 1, `RACES` 1,000 |
| `app.answers` | **Implemented (Stage 9a; the words in 9b).** `Answers(races, sim).ask(race, driver, place, n=None, stop=...) -> dict`, or None if it was dropped: `start`, `n`, `full`; `before` and `after` (`win`, `podium`, `finish`, `team_points`, `places`, `out`); `change` and `give_or_take` (half of the 95% interval) for the first four; `sentence` and `margin`, the same in words. A finish that never happened is null |
| Local server | **Implemented (Stage 9a; the page in 9b).** `GET /`: the page. `GET /api/races`: the `races`, each with its starters in their real order (`driver`, `code`, `name`, `team`, `team_name`, `qualifying`, `pit_lane`); since 9c also `examples`, the real grid drops of three places or more (`race`, `driver`, and as `place` where they qualified), the biggest first. `GET /api/answer?race=ID&driver=ID&place=N[&n=RACES]`: one answer. Errors are `{"error": text}`: 400 for a bad question, 403 for a request under another host name, 404 for another address. CLI: `f1sim app [--no-browser] [--port 8026] [--workers] [--season] [--data-dir]` |
| `estimation.explain.compare_segments` | **Implemented (Stage 7b).** `compare_segments(session, traces, segmentation, driver_team, team, rival=None) -> SegmentComparison` (`difference`, `low`, `high`, `total`, `speed`, `table()`) |
| Export CLI | **Implemented (Stage 7b).** `f1sim plot RECORD [--chart A,B] [--format png or svg] [--out FOLDER]`; `f1sim export RECORD [--format xlsx,md,png] [--tables A,B] [--out FOLDER]`; both take `--sim`, `--pick`, `--cars`, `--against`, `--strategy` and `--tyres` for one race, and `--predictor` for a backtest. `f1sim segments map EVENT [--team ferrari] [--against TEAM] [--session race or qualifying] [--out FILE] [--table FILE.csv]`; `f1sim compare ... --plot FILE` |
| Report CLI | **Implemented (Stage 7a).** `f1sim simulate (--demo or --event ID) [--model M] [--strategy FILE] [--tyres lap-time or plan-choice] [--set NAME=VALUE] [--scenario]`; `f1sim inspect RECORD (--sim N or --pick best, median or worst) [--cars A,B] [--against CAR] [--laps] [--strategy FINALIST] [--tyres] [--out FILE.md]`; `f1sim report RECORD [--out FILE.md]`; `f1sim experiments list [--event]`, `show RECORD`, `compare A B... [--out]`, `reproduce RECORD --sim N`. RECORD is an experiment or an optimiser run. `f1sim optimise --no-store` |
| Strategy CLI | **Implemented (Stage 6a).** `f1sim strategy create --name N --car DRIVER=STINTS [--event] --out FILE`; `f1sim strategy show FILE`; `f1sim strategy validate FILE --event ID [--model]`; `f1sim compare FILE... --event ID [--tyres both] [--model M] [-n 1000] [--seed] [--workers] [--no-model-plan] [--out FILE.md]`: since Stage 6b in the strategy environment, under both sets of tyre costs; `--model v5b` runs exactly that model, as in 6a. `f1sim optimise --event ID [--manual FILE...] [--objective points] [--mode joint] [--tyres both] [-n 1000] [--seed] [--workers] [--max-stops] [--out FILE.md] [--save-best DIR] [--force]` (6b). Invalid strategies exit 8 (`StrategyValidationError`) |
| Per-car strategy parameters | **Implemented (Stage 6a).** `policy.car.<car_id>.*` (the fields of `policy.*`; present when `policy.car.<car_id>.min_stint_laps` is) → `RaceConfig.car_policies`; `strategy.energy_modes.<car_id>` (per stint); `strategy.fixed.<car_id>` (keeps the template's plan when others draw from `strategy.menu`) |
| `estimation.v4` | **Implemented (Stage 5c).** `build_inputs_v4(view, prerace, settings, history, incident_history, stop_history, *, config_v1, config_v2, config, variant) -> V4Inputs`; `VARIANTS` v4, v4b, v4c; `load_v4_config()` (`config/model_v4.yaml`); `StrategyFactsCache`; `plan_model`; `policy_params` |
| `estimation.season_profiles` | **Implemented (Stage 4c).** `load_season(view, holdout) -> Season`; `driver_table(season)`; `deg_multipliers(season, by=driver_id|team_id)`; `start_gains`; `quali_gap_to_teammate`; `consistency`; `team_event_rows(season, team)`; `render_drivers`, `render_team`. CLI: `f1sim profiles drivers [--out]`, `f1sim profiles team <team> [--out]` (D-049) |
| `DataView.telemetry` | **Implemented (Stage 4b).** `view.telemetry(session_id, driver_id) -> DataFrame` (time UTC, speed_mps, throttle, brake, gear, rpm). It is read from the raw cache (`DataView(..., raw_root=...)`, default `<data dir>/raw`) and becomes readable exactly when the session's laps do. A holdout event or an unavailable session raises `LeakageError`; a file that is not frozen raises `MissingDataError` |
| `estimation.traces` | **Implemented (Stage 4b).** `lap_traces(car, laps, driver_id, lap_length_m, *, reference=None) -> list[LapTrace]`. Each trace has t, d (scaled to the lap length), v, throttle, brake, scale, offset_s and correlation; `segment_times(boundaries)`, `time_at(d)`, `on_grid(grid)`. With a reference, each lap is first aligned by its speed trace. Laps that are stale, gappy, badly scaled or poorly correlated are skipped (D-047) |
| `estimation.segments` | **Implemented (Stage 4b).** `segment_circuit(traces, *, circuit_id, event_id, session_id, lap_length_m, sector_ends_m) -> Segmentation` (segments with kind straight, braking, corner or traction, sector, and speed range); `validate()`; `save`, `load` (`config/circuits/<season>/<circuit_id>.yaml`, versioned and editable); `sector_ends_from_timing` |
| `estimation.profiles` | **Implemented (Stage 4b).** `event_traces(view, event_id, lap_length_m) -> EventTraces` (aligned fast qualifying laps and representative race laps); `segment_table`; `team_profile -> Profile` (by_kind, by_kind_frac, by_sector, lap_gap, per_segment); `clipping` |
| `estimation.explain` | **Implemented (Stage 4b).** `explain(view, event_id, team, segmentation, traces) -> Markdown`; `bootstrap_gaps` (95% intervals over laps). CLI: `f1sim segments build <event_id> [--check]`, `f1sim segments explain <event_id> --team ferrari [--out file.md]` |
| `data.telemetry` | **Implemented (Stage 4a).** `plan(view, session_codes) -> list[PlannedRequest]`; `run_telemetry(data_dir, requests, *, offline, dry_run, limit, ...) -> TelemetryReport` (sizes served and stored). CLI: `f1sim data telemetry [--sessions Q,R] [--limit N] [--offline] [--dry-run]` |
| Backtest records | **Implemented (Stage 3; schema 2 in Stage 4a; models v2, v2b, v2c in 5a; v3, v3b, v3c in 5b; v4, v4b, v4c in 5c; v5, v5b, v5c with D-054; v6, v6b, v6c in 5d; v7, v7b, v7c, v7d in 8a).** `run_backtest(..., models=("v0", "v1", ...))`: each model's race metrics and component metrics; `paired` and `component_paired` are against the last model listed. `metrics.parquet` also holds `component.<metric>` rows. Earlier: |
| Backtest records (Stage 3) | **Implemented (Stage 3).** `<data dir>/backtests/<backtest_id>/`: `manifest.json` (+ `.sha256`), `metrics`, `forecasts`, `outcomes` and `params` Parquet tables (D-041). CLI: `f1sim validate backtest [-n] [--seed] [--workers] [--events] [--bootstrap] [--markdown] [--no-store]` |

## 8. Errors and exit codes (implemented: `f1sim/errors.py`)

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
| `SourceError` | A data source could not be reached, or kept refusing a request after polite retries (added in Stage 1b) | 9 |

A planned command that is not built yet (for example `f1sim optimise` in Stage 1) prints which stage delivers it and exits with code 1.

## 9. Parameter names used by the engine (Stage 1; Stage 4a and 4c additions in section 7)

`circuit.lap_length_m`, `circuit.sector_fraction`, `pace.reference_lap_s`, `pace.car_offset_s.<team_id>`, `pace.driver_offset_s.<driver_id>`, `pace.lap_noise_sd_s.<driver_id>`, `tyre.<ROLE>.offset_s`, `tyre.<ROLE>.deg_s_per_lap`, `tyre.deg_multiplier.<team_id>`, `fuel.start_mass_kg`, `fuel.burn_kg_per_lap`, `fuel.time_per_kg_s`, `pit.lane_loss_s`, `pit.stationary_s.<team_id>`, `traffic.min_gap_s`, `overtake.p_max`, `overtake.steepness_per_s`, `overtake.threshold_s`, `start.grid_slot_gap_s`, `reg.points_full_distance`, `reg.classification_min_share`, `reg.dry_specs_required`. Units are in the parameter table (`f1sim params show --demo`).
