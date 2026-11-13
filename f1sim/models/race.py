"""Engine input and output (CONTRACTS.md section 5).

`RaceConfig` holds plain numbers only: no provenance, no distributions. Arrays are copied and made
read-only. Every check that can be made without running the race is made here, so a malformed config is
refused before the engine starts (brief rule 11).

Units: seconds, metres, kilograms (CONTRACTS.md 1.1). `n` is the number of cars and `L` the number of
scheduled laps; arrays over cars are in `car_index` order (entries sorted by `car_id`).
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from typing import Mapping

import numpy as np

from f1sim.errors import ConfigError

FINISHED = "FINISHED"
LAPPED = "LAPPED"
NOT_CLASSIFIED = "NOT_CLASSIFIED"
RETIRED = "RETIRED"
DNS = "DNS"
DSQ = "DSQ"

# Lap-time components, in the order they are summed. Each lap time equals the sum of these exactly
# (integrity check 6), which is what makes time-loss attribution exact.
ATTRIBUTION_COMPONENTS = (
    "reference",         # reference lap time of the circuit
    "car",               # car (team) pace offset
    "driver",            # driver pace offset
    "tyre_compound",     # compound offset
    "tyre_degradation",  # linear degradation x tyre age
    "fuel",              # time per kg x fuel mass at the start of the lap
    "noise",             # lap-to-lap variation
    "traffic",           # time lost behind another car, or after being passed
    "pit_lane",          # pit-lane loss, on the lap the car enters the pits
    "pit_stationary",    # stationary time, same lap
)


def _array(values: object, dtype: type, shape: tuple[int, ...] | None, name: str) -> np.ndarray:
    try:
        arr = np.array(values, dtype=dtype, copy=True)
    except (TypeError, ValueError) as exc:
        raise ConfigError(f"{name}: {exc}") from None
    if shape is not None and arr.shape != shape:
        raise ConfigError(f"{name}: expected shape {shape}, got {arr.shape}")
    if arr.dtype.kind == "f" and not np.all(np.isfinite(arr)):
        raise ConfigError(f"{name}: contains a missing or non-finite value")
    arr.setflags(write=False)
    return arr


def _finite(value: object, name: str, *, minimum: float | None = None, maximum: float | None = None) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float, np.integer, np.floating)):
        raise ConfigError(f"{name}: expected a number, got {value!r}")
    value = float(value)
    if not math.isfinite(value):
        raise ConfigError(f"{name}: value is not finite")
    if minimum is not None and value < minimum:
        raise ConfigError(f"{name}: {value} is below the minimum {minimum}")
    if maximum is not None and value > maximum:
        raise ConfigError(f"{name}: {value} is above the maximum {maximum}")
    return value


def _whole(value: object, name: str, *, minimum: int = 0) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
        raise ConfigError(f"{name}: expected a whole number, got {value!r}")
    if int(value) < minimum:
        raise ConfigError(f"{name}: {value} is below the minimum {minimum}")
    return int(value)


def _nonneg(arr: np.ndarray, name: str) -> None:
    if np.any(arr < 0):
        raise ConfigError(f"{name}: negative values are not allowed")


@dataclass(frozen=True, eq=False)
class CarsConfig:
    car_ids: tuple[str, ...]
    team_index: np.ndarray       # (n,) int
    grid_position: np.ndarray    # (n,) int, a permutation of 1..n
    start_offset_s: np.ndarray   # (n,) s: when each car's first lap starts, relative to the start signal

    def __post_init__(self) -> None:
        ids = tuple(self.car_ids)
        n = len(ids)
        if n < 1:
            raise ConfigError("a race needs at least one car")
        if list(ids) != sorted(set(ids)):
            raise ConfigError("car_ids must be unique and sorted (car_index order)")
        object.__setattr__(self, "car_ids", ids)
        object.__setattr__(self, "team_index", _array(self.team_index, np.int64, (n,), "cars.team_index"))
        grid = _array(self.grid_position, np.int64, (n,), "cars.grid_position")
        if sorted(grid.tolist()) != list(range(1, n + 1)):
            raise ConfigError("cars.grid_position must place every car exactly once, positions 1..n")
        object.__setattr__(self, "grid_position", grid)
        start = _array(self.start_offset_s, np.float64, (n,), "cars.start_offset_s")
        _nonneg(start, "cars.start_offset_s")
        object.__setattr__(self, "start_offset_s", start)

    @property
    def n(self) -> int:
        return len(self.car_ids)


@dataclass(frozen=True, eq=False)
class PaceConfig:
    reference_lap_s: float
    sector_fraction: np.ndarray   # (3,), sums to 1
    car_offset_s: np.ndarray      # (n,)
    driver_offset_s: np.ndarray   # (n,)
    lap_noise_sd_s: np.ndarray    # (n,)

    def __post_init__(self) -> None:
        object.__setattr__(self, "reference_lap_s", _finite(self.reference_lap_s, "pace.reference_lap_s", minimum=1e-9))
        frac = _array(self.sector_fraction, np.float64, (3,), "pace.sector_fraction")
        if np.any(frac <= 0) or abs(float(frac.sum()) - 1.0) > 1e-9:
            raise ConfigError("pace.sector_fraction must be three positive shares summing to 1")
        object.__setattr__(self, "sector_fraction", frac)
        for name in ("car_offset_s", "driver_offset_s", "lap_noise_sd_s"):
            object.__setattr__(self, name, _array(getattr(self, name), np.float64, None, f"pace.{name}"))
        _nonneg(self.lap_noise_sd_s, "pace.lap_noise_sd_s")


@dataclass(frozen=True, eq=False)
class TyreConfig:
    """Degradation is `deg_s_per_lap x age` (linear), unless `deg_table_s` is given.

    `deg_table_s[i, k, a]` is then car i's time loss on compound k at tyre age a, from an estimated curve.
    Ages beyond the table use its last column. Table values may be negative (a tyre faster once up to
    temperature); the linear rate may not.
    """

    compounds: tuple[str, ...]     # e.g. ("SOFT", "MEDIUM", "HARD"); index k is used everywhere else
    is_dry: np.ndarray             # (k,) bool
    offset_s: np.ndarray           # (n, k)
    deg_s_per_lap: np.ndarray      # (n, k), >= 0
    deg_table_s: np.ndarray | None = None   # (n, k, A), optional

    def __post_init__(self) -> None:
        comps = tuple(self.compounds)
        if not comps or len(set(comps)) != len(comps):
            raise ConfigError("tyres.compounds must be a non-empty list of distinct names")
        object.__setattr__(self, "compounds", comps)
        object.__setattr__(self, "is_dry", _array(self.is_dry, np.bool_, (len(comps),), "tyres.is_dry"))
        object.__setattr__(self, "offset_s", _array(self.offset_s, np.float64, None, "tyres.offset_s"))
        deg = _array(self.deg_s_per_lap, np.float64, None, "tyres.deg_s_per_lap")
        _nonneg(deg, "tyres.deg_s_per_lap")
        object.__setattr__(self, "deg_s_per_lap", deg)
        if self.deg_table_s is not None:
            table = _array(self.deg_table_s, np.float64, None, "tyres.deg_table_s")
            if table.ndim != 3 or table.shape[2] < 1:
                raise ConfigError("tyres.deg_table_s must have shape (cars, compounds, ages)")
            object.__setattr__(self, "deg_table_s", table)


@dataclass(frozen=True, eq=False)
class FuelConfig:
    start_kg: np.ndarray           # (n,)
    burn_kg_per_lap: np.ndarray    # (n,)
    time_per_kg_s: np.ndarray      # (n,) lap-time cost of each kg carried

    def __post_init__(self) -> None:
        for name in ("start_kg", "burn_kg_per_lap", "time_per_kg_s"):
            arr = _array(getattr(self, name), np.float64, None, f"fuel.{name}")
            _nonneg(arr, f"fuel.{name}")
            object.__setattr__(self, name, arr)


@dataclass(frozen=True, eq=False)
class PitConfig:
    lane_loss_s: float             # time lost driving through the pit lane instead of past it
    stationary_s: np.ndarray       # (n,) fixed stationary time in Stage 1

    def __post_init__(self) -> None:
        object.__setattr__(self, "lane_loss_s", _finite(self.lane_loss_s, "pit.lane_loss_s", minimum=0.0))
        arr = _array(self.stationary_s, np.float64, None, "pit.stationary_s")
        _nonneg(arr, "pit.stationary_s")
        object.__setattr__(self, "stationary_s", arr)


@dataclass(frozen=True, eq=False)
class TrafficConfig:
    min_gap_s: float               # a following car cannot cross the line closer than this behind
    overtake_p_max: float          # ceiling of the per-lap pass probability
    overtake_steepness_per_s: float
    overtake_threshold_s: float    # pace advantage (s per lap) at which the chance is half the ceiling

    def __post_init__(self) -> None:
        object.__setattr__(self, "min_gap_s", _finite(self.min_gap_s, "traffic.min_gap_s", minimum=0.0))
        object.__setattr__(self, "overtake_p_max", _finite(self.overtake_p_max, "traffic.overtake_p_max", minimum=0.0, maximum=1.0))
        object.__setattr__(self, "overtake_steepness_per_s", _finite(self.overtake_steepness_per_s, "traffic.overtake_steepness_per_s", minimum=0.0))
        object.__setattr__(self, "overtake_threshold_s", _finite(self.overtake_threshold_s, "traffic.overtake_threshold_s"))


@dataclass(frozen=True, eq=False)
class RulesConfig:
    points: tuple[float, ...]      # points for positions 1, 2, ... (full-distance table)
    classification_share: float    # classified only with at least floor(share x winner's laps)
    dry_specs_required: int        # dry specifications each car must use in a dry race

    def __post_init__(self) -> None:
        pts = tuple(_finite(p, "rules.points", minimum=0.0) for p in self.points)
        object.__setattr__(self, "points", pts)
        object.__setattr__(self, "classification_share", _finite(self.classification_share, "rules.classification_share", minimum=1e-9, maximum=1.0))
        object.__setattr__(self, "dry_specs_required", _whole(self.dry_specs_required, "rules.dry_specs_required"))


@dataclass(frozen=True, eq=False)
class CarPlan:
    """A fixed plan: starting compound and tyre age, then (pit lap, compound fitted) for each stop.

    Stage 1 has no contingency rules (those are strategy policies, Stage 5). A stop on lap `l` means the
    car enters the pits at the end of lap `l` and starts lap `l + 1` on a new set (tyre age 0).
    """

    start_compound: int
    start_tyre_age_laps: int
    stops: tuple[tuple[int, int], ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "start_compound", _whole(self.start_compound, "plan.start_compound"))
        object.__setattr__(self, "start_tyre_age_laps", _whole(self.start_tyre_age_laps, "plan.start_tyre_age_laps"))
        stops = tuple((_whole(lap, "plan.stop_lap", minimum=1), _whole(comp, "plan.stop_compound")) for lap, comp in self.stops)
        laps = [lap for lap, _ in stops]
        if laps != sorted(set(laps)):
            raise ConfigError("plan stop laps must be strictly increasing")
        object.__setattr__(self, "stops", stops)


@dataclass(frozen=True, eq=False)
class RaceConfig:
    """Everything one simulated race needs, as plain numbers (CONTRACTS.md 5.1)."""

    event_id: str
    n_laps: int
    lap_length_m: float
    master_seed: int
    simulation_index: int
    cars: CarsConfig
    pace: PaceConfig
    tyres: TyreConfig
    fuel: FuelConfig
    pit: PitConfig
    traffic: TrafficConfig
    rules: RulesConfig
    plans: tuple[CarPlan, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.event_id, str) or not self.event_id:
            raise ConfigError("event_id must be non-empty text")
        laps = _whole(self.n_laps, "n_laps", minimum=1)
        object.__setattr__(self, "n_laps", laps)
        object.__setattr__(self, "lap_length_m", _finite(self.lap_length_m, "lap_length_m", minimum=1e-9))
        _whole(self.master_seed, "master_seed")
        _whole(self.simulation_index, "simulation_index")
        n, k = self.cars.n, len(self.tyres.compounds)
        shapes = {
            "pace.car_offset_s": (self.pace.car_offset_s, (n,)),
            "pace.driver_offset_s": (self.pace.driver_offset_s, (n,)),
            "pace.lap_noise_sd_s": (self.pace.lap_noise_sd_s, (n,)),
            "tyres.offset_s": (self.tyres.offset_s, (n, k)),
            "tyres.deg_s_per_lap": (self.tyres.deg_s_per_lap, (n, k)),
            "fuel.start_kg": (self.fuel.start_kg, (n,)),
            "fuel.burn_kg_per_lap": (self.fuel.burn_kg_per_lap, (n,)),
            "fuel.time_per_kg_s": (self.fuel.time_per_kg_s, (n,)),
            "pit.stationary_s": (self.pit.stationary_s, (n,)),
        }
        if self.tyres.deg_table_s is not None and self.tyres.deg_table_s.shape[:2] != (n, k):
            raise ConfigError(f"tyres.deg_table_s: expected shape ({n}, {k}, ages), got {self.tyres.deg_table_s.shape}")
        for name, (arr, shape) in shapes.items():
            if arr.shape != shape:
                raise ConfigError(f"{name}: expected shape {shape}, got {arr.shape}")
        plans = tuple(self.plans)
        if len(plans) != n:
            raise ConfigError(f"expected one plan per car ({n}), got {len(plans)}")
        for car_id, plan in zip(self.cars.car_ids, plans):
            for comp in [plan.start_compound] + [c for _, c in plan.stops]:
                if comp >= k:
                    raise ConfigError(f"{car_id}: plan uses compound index {comp}, but only {k} compounds exist")
            for lap, _ in plan.stops:
                if lap > laps - 1:
                    raise ConfigError(f"{car_id}: a stop on lap {lap} is not allowed in a {laps}-lap race (last stop lap is {laps - 1})")
        object.__setattr__(self, "plans", plans)
        fuel_left = self.fuel.start_kg - self.fuel.burn_kg_per_lap * laps
        if np.any(fuel_left < 0):
            short = [self.cars.car_ids[i] for i in np.flatnonzero(fuel_left < 0)]
            raise ConfigError(f"fuel would run out before the finish for: {', '.join(short)}")


@dataclass(frozen=True, eq=False)
class Classification:
    position: np.ndarray          # (n,) float; NaN = not classified (missing, never 0)
    classified: np.ndarray        # (n,) bool
    finish_status: tuple[str, ...]
    laps_completed: np.ndarray    # (n,) int
    total_time_s: np.ndarray      # (n,) s from the start signal to the car's last completed crossing
    time_penalties_s: np.ndarray  # (n,) s; 0.0 here means no penalty was given (Stage 1 gives none)
    points: np.ndarray            # (n,) float


@dataclass(frozen=True, eq=False)
class LapTable:
    """Per car and lap, shape (n, L). Values for laps a car did not complete are NaN (or False for flags)."""

    completed: np.ndarray         # bool
    lap_time_s: np.ndarray
    sector_time_s: np.ndarray     # (n, L, 3)
    cumulative_time_s: np.ndarray # time of crossing the line at the end of the lap, from the start signal
    position: np.ndarray          # order at the line on that lap, 1 = first
    gap_to_leader_s: np.ndarray   # to the first car to complete that lap
    compound: np.ndarray          # compound index during the lap (float so that NaN can mark "not driven")
    tyre_age_laps: np.ndarray     # laps already run on the set at the start of the lap
    fuel_kg: np.ndarray           # fuel mass at the start of the lap
    pit_in: np.ndarray            # bool: the car entered the pits at the end of this lap
    pit_out: np.ndarray           # bool: the lap started from the pit lane
    in_traffic: np.ndarray        # bool: the car lost time to another car on this lap


@dataclass(frozen=True)
class RaceEvent:
    lap: int
    race_time_s: float
    kind: str                     # START, PIT_STOP, OVERTAKE, TYRE_RULE_BREACH, FINISH in Stage 1
    car_index: int | None = None
    other_car_index: int | None = None
    detail: str = ""


@dataclass(frozen=True)
class CheckOutcome:
    check: str
    status: str                   # "passed", "failed" or "not_applicable"
    message: str = ""


@dataclass(frozen=True, eq=False)
class RaceResult:
    event_id: str
    master_seed: int
    simulation_index: int
    car_ids: tuple[str, ...]
    compounds: tuple[str, ...]
    n_laps: int
    classification: Classification
    laps: LapTable
    attribution: Mapping[str, np.ndarray]   # component -> (n, L)
    events: tuple[RaceEvent, ...]
    integrity: tuple[CheckOutcome, ...] = ()

    @property
    def integrity_failures(self) -> tuple[CheckOutcome, ...]:
        return tuple(o for o in self.integrity if o.status == "failed")


def _canonical_float_bytes(arr: np.ndarray) -> bytes:
    a = np.ascontiguousarray(arr, dtype="<f8")
    a = np.where(np.isnan(a), np.nan, a)  # one NaN bit pattern
    return a.tobytes()


def result_hash(result: RaceResult) -> str:
    """SHA-256 of a canonical byte form of everything the race produced (integrity outcomes excluded)."""
    h = hashlib.sha256()
    meta = {
        "event_id": result.event_id, "master_seed": result.master_seed, "simulation_index": result.simulation_index,
        "car_ids": list(result.car_ids), "compounds": list(result.compounds), "n_laps": result.n_laps,
        "finish_status": list(result.classification.finish_status),
        "events": [[e.lap, repr(e.race_time_s), e.kind, e.car_index, e.other_car_index, e.detail] for e in result.events],
    }
    h.update(json.dumps(meta, sort_keys=True, separators=(",", ":")).encode("utf-8"))
    c = result.classification
    for arr in (c.position, c.total_time_s, c.time_penalties_s, c.points):
        h.update(_canonical_float_bytes(arr))
    for arr in (c.classified, c.laps_completed):
        h.update(np.ascontiguousarray(arr, dtype="<i8").tobytes())
    lt = result.laps
    for arr in (lt.lap_time_s, lt.sector_time_s, lt.cumulative_time_s, lt.position, lt.gap_to_leader_s,
                lt.compound, lt.tyre_age_laps, lt.fuel_kg):
        h.update(_canonical_float_bytes(arr))
    for arr in (lt.completed, lt.pit_in, lt.pit_out, lt.in_traffic):
        h.update(np.ascontiguousarray(arr, dtype="<i8").tobytes())
    for name in sorted(result.attribution):
        h.update(name.encode("utf-8"))
        h.update(_canonical_float_bytes(result.attribution[name]))
    return h.hexdigest()
