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
    "tyre_compound",     # compound offset, plus the wet-track penalty of its tyre family (Stage 5d)
    "tyre_degradation",  # linear degradation x tyre age
    "fuel",              # time per kg x fuel mass at the start of the lap
    "energy",            # energy mode: attack gains time, save costs time, neutral 0 (Stage 4c)
    "noise",             # lap-to-lap variation
    "traffic",           # time lost behind another car, or after being passed
    "neutralisation",    # time lost under a Safety Car or VSC, or gained at a red-flag restart (Stage 5a)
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
    """Pit stops (MATHS.md 9; DECISIONS.md D-052).

    A stop's stationary time is `stationary_s` x exp(`stationary_log_sd` x z), so `stationary_s` is the
    median. With probability `delay_prob`, a delay drawn uniformly from `delay_s` is added. With
    `queue_buffer_s` set, a team's second car in on the same lap waits until the first has left plus the
    buffer (a double stack); the wait is part of the stop's stationary time. The defaults (0, 0, (), None)
    give the fixed stationary time of Stage 1.
    """

    lane_loss_s: float             # time lost driving through the pit lane instead of past it
    stationary_s: np.ndarray       # (n,) median stationary time
    stationary_log_sd: float = 0.0
    delay_prob: float = 0.0
    delay_s: tuple[float, ...] = ()
    queue_buffer_s: float | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "lane_loss_s", _finite(self.lane_loss_s, "pit.lane_loss_s", minimum=0.0))
        arr = _array(self.stationary_s, np.float64, None, "pit.stationary_s")
        _nonneg(arr, "pit.stationary_s")
        object.__setattr__(self, "stationary_s", arr)
        object.__setattr__(self, "stationary_log_sd", _finite(self.stationary_log_sd, "pit.stationary_log_sd", minimum=0.0))
        object.__setattr__(self, "delay_prob", _finite(self.delay_prob, "pit.delay_prob", minimum=0.0, maximum=1.0))
        delays = tuple(_finite(x, "pit.delay_s", minimum=0.0) for x in self.delay_s)
        if self.delay_prob > 0 and not delays:
            raise ConfigError("pit.delay_prob is above 0 but pit.delay_s lists no delays")
        object.__setattr__(self, "delay_s", delays)
        if self.queue_buffer_s is not None:
            object.__setattr__(self, "queue_buffer_s", _finite(self.queue_buffer_s, "pit.queue_buffer_s", minimum=0.0))

    @property
    def random(self) -> bool:
        """Does a stop's stationary time need random numbers?"""
        return self.stationary_log_sd > 0 or self.delay_prob > 0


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


SAVE, NEUTRAL, ATTACK = -1, 0, 1     # energy modes; index into the mode arrays is mode + 1


@dataclass(frozen=True, eq=False)
class EnergyConfig:
    """Battery state of charge (SoC) and energy modes (MATHS.md 5; DECISIONS.md D-048).

    Each lap a car's SoC changes by its mode's `mode_delta_mj` (save > 0, neutral 0, attack < 0), and its lap
    time by `mode_time_s` (save > 0, neutral 0, attack < 0). Neutral is the pace already measured, so it adds
    nothing. A mode that would take SoC outside [0, window] is run as neutral for that lap.

    Recharge per lap is `neutral_recharge_mj` plus what a save mode stores. It may not exceed
    `recharge_limit_mj`, plus `overtake_extra_mj` on a lap with Overtake.

    Overtake: a car starting a lap (lap 2 on) less than `detection_gap_s` behind the car ahead on the road
    has it for that lap. It raises the Recharge allowance and adds `overtake_pass_bonus` to that car's pass
    probability. Both default to having no effect on race outcomes (bonus 0) until calibrated (Stage 5).
    """

    soc_window_mj: float
    start_soc_mj: np.ndarray          # (n,)
    recharge_limit_mj: float
    overtake_extra_mj: float
    neutral_recharge_mj: float
    mode_delta_mj: np.ndarray         # (n, 3): save, neutral, attack
    mode_time_s: np.ndarray           # (n, 3): save, neutral, attack
    detection_gap_s: float
    overtake_pass_bonus: float = 0.0

    def __post_init__(self) -> None:
        w = _finite(self.soc_window_mj, "energy.soc_window_mj", minimum=1e-9)
        object.__setattr__(self, "soc_window_mj", w)
        start = _array(self.start_soc_mj, np.float64, None, "energy.start_soc_mj")
        if np.any(start < 0) or np.any(start > w):
            raise ConfigError("energy.start_soc_mj must lie inside the state-of-charge window")
        object.__setattr__(self, "start_soc_mj", start)
        lim = _finite(self.recharge_limit_mj, "energy.recharge_limit_mj", minimum=0.0)
        object.__setattr__(self, "recharge_limit_mj", lim)
        object.__setattr__(self, "overtake_extra_mj", _finite(self.overtake_extra_mj, "energy.overtake_extra_mj", minimum=0.0))
        base = _finite(self.neutral_recharge_mj, "energy.neutral_recharge_mj", minimum=0.0)
        object.__setattr__(self, "neutral_recharge_mj", base)
        delta = _array(self.mode_delta_mj, np.float64, None, "energy.mode_delta_mj")
        tcost = _array(self.mode_time_s, np.float64, None, "energy.mode_time_s")
        if delta.ndim != 2 or delta.shape[1] != 3 or tcost.shape != delta.shape:
            raise ConfigError("energy.mode_delta_mj and mode_time_s must have shape (cars, 3): save, neutral, attack")
        if np.any(delta[:, 0] < 0) or np.any(delta[:, 1] != 0) or np.any(delta[:, 2] > 0):
            raise ConfigError("energy.mode_delta_mj: save must store (>= 0), neutral 0, attack spend (<= 0)")
        if np.any(tcost[:, 0] < 0) or np.any(tcost[:, 1] != 0) or np.any(tcost[:, 2] > 0):
            raise ConfigError("energy.mode_time_s: save must cost time (>= 0), neutral 0, attack gain (<= 0)")
        if np.any(base + delta[:, 0] > lim + 1e-12):
            raise ConfigError("energy: neutral recharge plus a save would exceed the Recharge limit")
        object.__setattr__(self, "mode_delta_mj", delta)
        object.__setattr__(self, "mode_time_s", tcost)
        object.__setattr__(self, "detection_gap_s", _finite(self.detection_gap_s, "energy.detection_gap_s", minimum=0.0))
        object.__setattr__(self, "overtake_pass_bonus",
                           _finite(self.overtake_pass_bonus, "energy.overtake_pass_bonus", minimum=0.0, maximum=1.0))


GREEN, SAFETY_CAR, VSC, RED_FLAG = 0, 1, 2, 3     # track status per lap
TRACK_STATUS_NAMES = {GREEN: "GREEN", SAFETY_CAR: "SC", VSC: "VSC", RED_FLAG: "RED"}


@dataclass(frozen=True, eq=False)
class IncidentConfig:
    """Retirements, non-starts and neutralisations (MATHS.md 11 and 12; DECISIONS.md D-050).

    **Retirements.** Each car may fail to start (`dns_prob`). On lap 1 it retires with probability
    `lap1_hazard`, and on each later lap with `hazard_per_lap`. A retiring car does not complete that lap.

    **Neutralisations.** A retirement brings out a Safety Car, a VSC or a red flag with the given
    probabilities, starting on the next lap. Independently of retirements, `rate_*` periods per race start
    on laps drawn uniformly. Durations are drawn from `sc_laps` and `vsc_laps`. A red flag lasts one lap.

    **Under a Safety Car,** the first car laps at `sc_ratio` x the field's median clean lap. Each car behind
    laps at `sc_catchup_ratio` x its own clean lap, until it is `sc_queue_gap_s` behind the car ahead. That
    is what compresses the field. There is no passing.

    **Under a VSC,** every car laps at `vsc_ratio` x the field's median clean lap, so gaps are held.

    **A red flag lap** is run like a Safety Car lap. At its end the cars on the lead lap are re-spaced
    `restart_gap_s` apart (the gaps reset); a car a lap or more down keeps its time. Tyre changes under the
    red flag are not modelled.

    **Pit stops under either** are cheaper: the lane loss falls by (ratio - 1) x `pit_bypass_s`, the time
    the pit lane's length takes at racing speed (MATHS.md 9).

    `forced` schedules periods for scenarios and tests, as (kind, first lap 1-based, laps), kind in
    "SC", "VSC" or "RED".
    """

    hazard_per_lap: np.ndarray        # (n,)
    lap1_hazard: np.ndarray           # (n,)
    dns_prob: np.ndarray              # (n,)
    p_sc_given_retirement: float
    p_vsc_given_retirement: float
    p_red_given_retirement: float
    rate_sc: float
    rate_vsc: float
    rate_red: float
    sc_laps: tuple[int, ...]
    vsc_laps: tuple[int, ...]
    sc_ratio: float
    vsc_ratio: float
    sc_catchup_ratio: float
    sc_queue_gap_s: float
    restart_gap_s: float
    pit_bypass_s: float
    forced: tuple[tuple[str, int, int], ...] = ()

    def __post_init__(self) -> None:
        for name in ("hazard_per_lap", "lap1_hazard", "dns_prob"):
            arr = _array(getattr(self, name), np.float64, None, f"incidents.{name}")
            if np.any(arr < 0) or np.any(arr > 1):
                raise ConfigError(f"incidents.{name} must be probabilities in [0, 1]")
            object.__setattr__(self, name, arr)
        ps = [_finite(getattr(self, f"p_{k}_given_retirement"), f"incidents.p_{k}_given_retirement", minimum=0.0, maximum=1.0)
              for k in ("sc", "vsc", "red")]
        if sum(ps) > 1 + 1e-12:
            raise ConfigError("incidents: the Safety Car, VSC and red-flag probabilities after a retirement sum above 1")
        for k, v in zip(("sc", "vsc", "red"), ps):
            object.__setattr__(self, f"p_{k}_given_retirement", v)
        for name in ("rate_sc", "rate_vsc", "rate_red"):
            object.__setattr__(self, name, _finite(getattr(self, name), f"incidents.{name}", minimum=0.0))
        for name in ("sc_laps", "vsc_laps"):
            laps = tuple(_whole(x, f"incidents.{name}", minimum=1) for x in getattr(self, name))
            if not laps:
                raise ConfigError(f"incidents.{name} needs at least one duration")
            object.__setattr__(self, name, laps)
        for name in ("sc_ratio", "vsc_ratio", "sc_catchup_ratio"):
            object.__setattr__(self, name, _finite(getattr(self, name), f"incidents.{name}", minimum=1.0))
        if self.sc_catchup_ratio > self.sc_ratio:
            raise ConfigError("incidents.sc_catchup_ratio must not exceed sc_ratio (cars behind close up)")
        for name in ("sc_queue_gap_s", "restart_gap_s", "pit_bypass_s"):
            object.__setattr__(self, name, _finite(getattr(self, name), f"incidents.{name}", minimum=0.0))
        forced = []
        for kind, lap, laps in self.forced:
            if kind not in ("SC", "VSC", "RED"):
                raise ConfigError(f"incidents.forced: unknown kind {kind!r}")
            forced.append((str(kind), _whole(lap, "incidents.forced lap", minimum=1), _whole(laps, "incidents.forced laps", minimum=1)))
        object.__setattr__(self, "forced", tuple(forced))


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
    energy_modes: tuple[int, ...] = ()   # one per stint (SAVE, NEUTRAL, ATTACK); empty = neutral throughout

    def __post_init__(self) -> None:
        object.__setattr__(self, "start_compound", _whole(self.start_compound, "plan.start_compound"))
        object.__setattr__(self, "start_tyre_age_laps", _whole(self.start_tyre_age_laps, "plan.start_tyre_age_laps"))
        stops = tuple((_whole(lap, "plan.stop_lap", minimum=1), _whole(comp, "plan.stop_compound")) for lap, comp in self.stops)
        laps = [lap for lap, _ in stops]
        if laps != sorted(set(laps)):
            raise ConfigError("plan stop laps must be strictly increasing")
        object.__setattr__(self, "stops", stops)
        modes = tuple(int(m) for m in self.energy_modes)
        if modes and (len(modes) != len(stops) + 1 or any(m not in (SAVE, NEUTRAL, ATTACK) for m in modes)):
            raise ConfigError(f"plan energy_modes must give one of -1, 0, 1 for each of the {len(stops) + 1} stints")
        object.__setattr__(self, "energy_modes", modes)


@dataclass(frozen=True, eq=False)
class PolicyConfig:
    """Contingency rules on top of each car's plan, the same for every car (MATHS.md 14; DECISIONS.md D-053).

    Evaluated once per lap, before the pit entry, in this order:
    1. **Planned stop:** the next planned stop is due (its lap has come).
    2. **Safety Car:** under a Safety Car, a car with a planned stop left takes it now if its stint will be at
       least `sc_min_stint_laps` laps old at the end of this lap.
    3. **VSC:** under a VSC, a car takes its next planned stop now if it is at most `vsc_window_laps` away.
    4. **Late stop:** under a Safety Car, a car with no planned stop left pits for compound `late_compound`
       if at most `late_laps_left` laps remain and its tyres will be at least `late_min_age` laps old.
    5. **Red flag:** with `red_flag_change`, every car running at the end of a red-flag lap fits the compound
       of its next planned stop (using that stop up) or, with none left, a fresh set of its compound. There is
       no lane or stationary time.

    When a planned stop is taken early, the later planned stops move so that every stint is at least
    `min_stint_laps` long, but never past the second-last lap. No contingency fires on the last lap.

    Team orders: with `hold_position`, teammates never pass each other on track.

    None of the rules is on by default. With `RaceConfig.policy` None the plans are followed exactly.
    """

    sc_min_stint_laps: int | None = None
    vsc_window_laps: int | None = None
    late_laps_left: int = 0
    late_min_age: int = 0
    late_compound: int = -1               # compound index; -1: the late-stop rule is off
    red_flag_change: bool = False
    min_stint_laps: int = 1
    hold_position: bool = False

    def __post_init__(self) -> None:
        for name in ("sc_min_stint_laps", "vsc_window_laps"):
            v = getattr(self, name)
            if v is not None:
                object.__setattr__(self, name, _whole(v, f"policy.{name}", minimum=0))
        for name in ("late_laps_left", "late_min_age"):
            object.__setattr__(self, name, _whole(getattr(self, name), f"policy.{name}", minimum=0))
        object.__setattr__(self, "late_compound", _whole(self.late_compound, "policy.late_compound", minimum=-1))
        object.__setattr__(self, "min_stint_laps", _whole(self.min_stint_laps, "policy.min_stint_laps", minimum=1))
        object.__setattr__(self, "red_flag_change", bool(self.red_flag_change))
        object.__setattr__(self, "hold_position", bool(self.hold_position))


SLICK, INTERMEDIATE, WET = 0, 1, 2      # tyre families
FAMILY_NAMES = ("SLICK", "INTERMEDIATE", "WET")


@dataclass(frozen=True, eq=False)
class WeatherConfig:
    """Rain, track wetness and the three tyre families (MATHS.md 13; DECISIONS.md D-055).

    **Rain** is a two-state chain over laps. Lap l is a rain lap with probability `rain_prob[l]` overall, and
    rain persists: P(rain | rain before) = p + rho (1 - p), P(rain | dry before) = p (1 - rho), rho =
    `persistence`. `forced_rain` schedules rain for scenarios and tests, as (first lap 1-based, laps).

    **Wetness** w in [0, 1], at the start of each lap. It starts at one of `start_wetness` (drawn per race,
    equal chances), rises by the race's wet rate on a rain lap (one of `wet_rates`, drawn per race: drizzle to
    a downpour) and falls by `dry_rate` on a dry lap.

    **Pace.** A lap on family f costs `penalty_base_s[f] + penalty_slope_s[f] x w` extra. It is part of the
    `tyre_compound` component. The crossovers are where two families' lines meet.

    **Tyre choice.** Each car has a margin: `switch_margin_s` + `switch_margin_sd_s` x |z|, z drawn per car.
    - At the start, a car whose planned compound's family is worse than the best family at the start wetness
      by more than its margin starts on the best family instead.
    - At the end of a lap (not the last), a car whose family will be worse than the best at the next lap's
      wetness by more than its margin pits for the best family. A planned stop taken while that is so fits
      the best family too.
    - While a car is on intermediates or wets, its planned stops wait. On its way back to slicks it fits the
      compound of its next planned stop (using that stop up) or, with none left, its plan's last compound.
    - At a red flag, a car on the wrong family changes for free (B5.14.4).

    The compound fitted for intermediates and wets is `family_compound[f]`. **Low Grip Conditions** hold at
    wetness `lgc_wetness` and above: Overtake is off. Retirement hazards are x (1 + (`hazard_factor` - 1) x w).
    """

    rain_prob: np.ndarray                   # (L,)
    persistence: float
    wet_rates: tuple[float, ...]
    dry_rate: float
    start_wetness: tuple[float, ...]
    family: tuple[int, ...]                 # per compound: SLICK, INTERMEDIATE or WET
    family_compound: tuple[int, int, int]   # compound fitted for each family; the slick entry is unused (-1)
    penalty_base_s: tuple[float, float, float]
    penalty_slope_s: tuple[float, float, float]
    switch_margin_s: float
    switch_margin_sd_s: float
    lgc_wetness: float
    hazard_factor: float = 1.0
    forced_rain: tuple[tuple[int, int], ...] = ()

    def __post_init__(self) -> None:
        rain = _array(self.rain_prob, np.float64, None, "weather.rain_prob")
        if rain.ndim != 1 or np.any(rain < 0) or np.any(rain > 1):
            raise ConfigError("weather.rain_prob must be one probability in [0, 1] per lap")
        object.__setattr__(self, "rain_prob", rain)
        object.__setattr__(self, "persistence", _finite(self.persistence, "weather.persistence", minimum=0.0, maximum=0.999))
        for name in ("wet_rates", "start_wetness"):
            vals = tuple(_finite(x, f"weather.{name}", minimum=0.0, maximum=1.0) for x in getattr(self, name))
            if not vals:
                raise ConfigError(f"weather.{name} needs at least one value")
            object.__setattr__(self, name, vals)
        object.__setattr__(self, "dry_rate", _finite(self.dry_rate, "weather.dry_rate", minimum=0.0, maximum=1.0))
        fam = tuple(_whole(f, "weather.family", minimum=0) for f in self.family)
        if any(f > WET for f in fam) or SLICK not in fam:
            raise ConfigError("weather.family must give each compound 0 (slick), 1 (intermediate) or 2 (wet), with a slick")
        object.__setattr__(self, "family", fam)
        fc = tuple(int(x) for x in self.family_compound)
        if len(fc) != 3:
            raise ConfigError("weather.family_compound needs one entry per family")
        for f in (INTERMEDIATE, WET):
            if fc[f] < 0 or fc[f] >= len(fam) or fam[fc[f]] != f:
                raise ConfigError(f"weather.family_compound: no {FAMILY_NAMES[f].lower()} compound at index {fc[f]}")
        object.__setattr__(self, "family_compound", fc)
        for name in ("penalty_base_s", "penalty_slope_s"):
            vals = tuple(_finite(x, f"weather.{name}", minimum=0.0) for x in getattr(self, name))
            if len(vals) != 3:
                raise ConfigError(f"weather.{name} needs one value per family")
            object.__setattr__(self, name, vals)
        for name in ("switch_margin_s", "switch_margin_sd_s"):
            object.__setattr__(self, name, _finite(getattr(self, name), f"weather.{name}", minimum=0.0))
        object.__setattr__(self, "lgc_wetness", _finite(self.lgc_wetness, "weather.lgc_wetness", minimum=0.0, maximum=1.0))
        object.__setattr__(self, "hazard_factor", _finite(self.hazard_factor, "weather.hazard_factor", minimum=0.0))
        forced = []
        for lap, laps in self.forced_rain:
            forced.append((_whole(lap, "weather.forced_rain lap", minimum=1), _whole(laps, "weather.forced_rain laps", minimum=1)))
        object.__setattr__(self, "forced_rain", tuple(forced))

    def penalty(self, family: np.ndarray, wetness: float) -> np.ndarray:
        """Extra lap time of each family index in `family` at this wetness."""
        base, slope = np.asarray(self.penalty_base_s), np.asarray(self.penalty_slope_s)
        return base[family] + slope[family] * wetness

    def best_family(self, wetness: float) -> int:
        return int(np.argmin(self.penalty(np.arange(3), wetness)))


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
    energy: EnergyConfig | None = None   # None: energy not modelled (state of charge recorded as missing)
    incidents: IncidentConfig | None = None   # None: no retirements or neutralisations (Stage 1 behaviour)
    policy: PolicyConfig | None = None        # None: plans are followed exactly (Stage 1 behaviour)
    weather: WeatherConfig | None = None      # None: a dry race, slicks only (the behaviour before Stage 5d)
    car_policies: tuple[PolicyConfig | None, ...] | None = None   # per car; an entry replaces `policy` (Stage 6a)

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
        if self.energy is not None and (self.energy.start_soc_mj.shape != (n,) or self.energy.mode_delta_mj.shape != (n, 3)):
            raise ConfigError(f"energy arrays must cover the {n} cars")
        if self.incidents is not None:
            inc = self.incidents
            if any(a.shape != (n,) for a in (inc.hazard_per_lap, inc.lap1_hazard, inc.dns_prob)):
                raise ConfigError(f"incident arrays must cover the {n} cars")
            for kind, lap, _ in inc.forced:
                if lap > self.n_laps:
                    raise ConfigError(f"incidents.forced: {kind} on lap {lap} of a {self.n_laps}-lap race")
        if self.weather is not None:
            w = self.weather
            if len(w.family) != k:
                raise ConfigError(f"weather.family gives {len(w.family)} compound(s), the race has {k}")
            if w.rain_prob.shape != (self.n_laps,):
                raise ConfigError(f"weather.rain_prob: expected one value per lap ({self.n_laps})")
            if any(w.family[c] != SLICK for c in range(k) if self.tyres.is_dry[c]) or \
                    any(w.family[c] == SLICK for c in range(k) if not self.tyres.is_dry[c]):
                raise ConfigError("weather.family must call exactly the dry compounds slicks")
            for lap, _ in w.forced_rain:
                if lap > self.n_laps:
                    raise ConfigError(f"weather.forced_rain: rain on lap {lap} of a {self.n_laps}-lap race")
        if self.policy is not None and self.policy.late_compound >= k:
            raise ConfigError(f"policy.late_compound {self.policy.late_compound} is not one of the {k} compounds")
        if self.car_policies is not None:
            cps = tuple(self.car_policies)
            if len(cps) != n:
                raise ConfigError(f"car_policies must give one entry (a PolicyConfig or None) per car ({n})")
            for car_id, cp in zip(self.cars.car_ids, cps):
                if cp is not None and not isinstance(cp, PolicyConfig):
                    raise ConfigError(f"car_policies: {car_id} needs a PolicyConfig or None")
                if cp is not None and cp.late_compound >= k:
                    raise ConfigError(f"{car_id}: late_compound {cp.late_compound} is not one of the {k} compounds")
            object.__setattr__(self, "car_policies", cps)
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


    def policy_of(self, car: int) -> PolicyConfig | None:
        """The policy car `car` runs: its own (Stage 6a), else the race's."""
        if self.car_policies is not None and self.car_policies[car] is not None:
            return self.car_policies[car]
        return self.policy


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
    soc_mj: np.ndarray            # state of charge at the start of the lap (NaN when energy is not modelled)
    recharge_mj: np.ndarray       # Recharge during the lap (NaN when energy is not modelled)
    energy_mode: np.ndarray       # mode actually run (-1 save, 0 neutral, 1 attack; NaN when not driven)
    overtake: np.ndarray          # bool: the car had Overtake on this lap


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
    track_status: np.ndarray | None = None  # (L,) GREEN, SAFETY_CAR, VSC or RED_FLAG per lap (None before Stage 5a)
    wetness: np.ndarray | None = None       # (L,) track wetness at the start of each lap (None without weather)
    rain: np.ndarray | None = None          # (L,) bool: a rain lap (None without weather)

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
                lt.compound, lt.tyre_age_laps, lt.fuel_kg, lt.soc_mj, lt.recharge_mj, lt.energy_mode):
        h.update(_canonical_float_bytes(arr))
    for arr in (lt.completed, lt.pit_in, lt.pit_out, lt.in_traffic, lt.overtake):
        h.update(np.ascontiguousarray(arr, dtype="<i8").tobytes())
    for name in sorted(result.attribution):
        h.update(name.encode("utf-8"))
        h.update(_canonical_float_bytes(result.attribution[name]))
    if result.track_status is not None:
        h.update(np.ascontiguousarray(result.track_status, dtype="<i8").tobytes())
    if result.wetness is not None:                 # Stage 5d: only with weather, so earlier hashes are unchanged
        h.update(_canonical_float_bytes(result.wetness))
        h.update(np.ascontiguousarray(result.rain, dtype="<i8").tobytes())
    return h.hexdigest()
