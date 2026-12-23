"""The race engine (CONTRACTS.md section 5): `simulate_race(RaceConfig) -> RaceResult`.

Pure: no file, network or clock access, no global state, no printing. The same RaceConfig always gives
the same RaceResult.

Stage 1 is a deliberately simple walking skeleton (brief section 17):

    clean lap = reference + car + driver + compound offset + degradation x tyre age
                + time per kg x fuel mass + noise sd x z
    lap       = clean lap + pit-lane loss + stationary time (on the lap the car pits) + traffic

Traffic and overtaking: each lap, cars are taken in the order they started the lap. A car that would
cross the line less than `min_gap_s` behind the car ahead makes one pass attempt, which succeeds with
probability  p_max / (1 + exp(-k (advantage - threshold))),  `advantage` being how much faster its clean
lap is. If it fails, the car is held `min_gap_s` behind. A faster car never passes automatically. Cars
in the pit lane take no part. Time lost this way is the `traffic` component.

The chequered flag falls when the leader completes the scheduled laps. Each other car takes the flag
the next time it crosses the line, so a lapped car completes fewer laps. Laps after a car has taken the
flag are discarded.

Energy (Stage 4c, `config.energy`, D-048): each car's state of charge moves by its stint's energy mode
(save stores, attack spends), and the mode's time effect is the `energy` component of the lap. A mode that
would leave the window is run as neutral. A car starting a lap less than the detection gap behind the car
ahead has Overtake on that lap. It adds `overtake_pass_bonus` to its pass probability, but only when the
bonus is above 0, so the default is exactly the Stage 1 behaviour.

Incidents (Stage 5a, `config.incidents`, D-050): non-starts, retirements on lap 1 and later, and
Safety Car, VSC and red-flag periods, triggered by retirements or independently (models.race.
IncidentConfig). The extra time on neutralised laps, and the gap gained at a red-flag restart, is the
`neutralisation` component. There is no passing under a Safety Car or VSC, and Overtake is off under a
Safety Car or red flag and on the lap after one. With `incidents` None the engine is exactly the Stage 4c
engine.

Weather (Stage 5d, `config.weather`, D-055): rain, track wetness and the three tyre families, with each
car switching family at the crossover by its own margin (models.race.WeatherConfig). The wet-track
penalty is part of the `tyre_compound` component. With `weather` None the engine is exactly the Stage 5c
engine.

Not modelled yet (later stages): sectors and segments beyond a fixed split of the lap, warm-up, track
evolution, collisions in battles and time limits.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, replace

import numpy as np

from f1sim.engine.integrity import check_integrity
from f1sim.models.race import (
    ATTRIBUTION_COMPONENTS, DNS, DSQ, FINISHED, GREEN, LAPPED, NOT_CLASSIFIED, RED_FLAG, RETIRED, SAFETY_CAR, SLICK,
    TRACK_STATUS_NAMES, VSC, Classification, LapTable, RaceConfig, RaceEvent, RaceResult,
)
from f1sim.models.seeding import RACE_LEVEL, Purpose, generator

_KIND_CODE = {"SC": SAFETY_CAR, "VSC": VSC, "RED": RED_FLAG}
_PRIORITY = {GREEN: 0, VSC: 1, SAFETY_CAR: 2, RED_FLAG: 3}


@dataclass(frozen=True, eq=False)
class RandomInputs:
    """All random numbers one race uses, drawn up front from per-car streams."""

    lap_noise_z: np.ndarray   # (n, L) standard normal, purpose LAP_NOISE
    overtake_u: np.ndarray    # (n, L) uniform on [0, 1), purpose OVERTAKE; used when the car attacks
    reliability_u: np.ndarray | None = None   # (n, L + 1) purpose RELIABILITY: [0] non-start, [l + 1] lap l
    trigger_u: np.ndarray | None = None       # (n, L, 2) purpose INCIDENT: neutralisation kind, duration
    independent: tuple[tuple[int, int, int], ...] = ()   # (code, first lap index, laps), purpose SAFETY_CAR
    pit_z: np.ndarray | None = None           # (n, L) standard normal, purpose PIT_STOP: stationary-time spread
    pit_u: np.ndarray | None = None           # (n, L, 2) uniform, purpose PIT_STOP: delay or not, which delay
    weather_u: np.ndarray | None = None       # (L,) uniform, purpose WEATHER, race level: rain or not per lap
    weather_pick: np.ndarray | None = None    # (2,) uniform, same stream: the wet rate and the start wetness
    margin_z: np.ndarray | None = None        # (n,) |standard normal|, purpose WEATHER per car: switching margin


def _independent_periods(config: RaceConfig) -> tuple[tuple[int, int, int], ...]:
    inc = config.incidents
    rng = generator(config.master_seed, config.simulation_index, Purpose.SAFETY_CAR, RACE_LEVEL)
    out = []
    for code, rate, durations in ((SAFETY_CAR, inc.rate_sc, inc.sc_laps), (VSC, inc.rate_vsc, inc.vsc_laps),
                                  (RED_FLAG, inc.rate_red, (1,))):
        count = int(rng.poisson(rate))
        for _ in range(count):
            start = int(rng.integers(0, max(1, config.n_laps - 1)))
            length = int(durations[int(rng.integers(0, len(durations)))])
            out.append((code, start, length))
    return tuple(out)


def draw_random_inputs(config: RaceConfig) -> RandomInputs:
    n, laps = config.cars.n, config.n_laps
    z = np.empty((n, laps))
    u = np.empty((n, laps))
    for car in range(n):
        z[car] = generator(config.master_seed, config.simulation_index, Purpose.LAP_NOISE, car).standard_normal(laps)
        u[car] = generator(config.master_seed, config.simulation_index, Purpose.OVERTAKE, car).random(laps)
    z.setflags(write=False)
    u.setflags(write=False)
    pit_z = pit_u = None
    if config.pit.random:
        pit_z, pit_u = np.empty((n, laps)), np.empty((n, laps, 2))
        for car in range(n):
            rng = generator(config.master_seed, config.simulation_index, Purpose.PIT_STOP, car)
            pit_z[car] = rng.standard_normal(laps)
            pit_u[car] = rng.random((laps, 2))
        pit_z.setflags(write=False)
        pit_u.setflags(write=False)
    wx = {}
    if config.weather is not None:
        rng = generator(config.master_seed, config.simulation_index, Purpose.WEATHER, RACE_LEVEL)
        wx = {"weather_u": rng.random(laps), "weather_pick": rng.random(2),
              "margin_z": np.abs(np.array([generator(config.master_seed, config.simulation_index, Purpose.WEATHER,
                                                     car).standard_normal() for car in range(n)]))}
        for arr in wx.values():
            arr.setflags(write=False)
    if config.incidents is None:
        return RandomInputs(z, u, pit_z=pit_z, pit_u=pit_u, **wx)
    rel = np.empty((n, laps + 1))
    trig = np.empty((n, laps, 2))
    for car in range(n):
        rel[car] = generator(config.master_seed, config.simulation_index, Purpose.RELIABILITY, car).random(laps + 1)
        trig[car] = generator(config.master_seed, config.simulation_index, Purpose.INCIDENT, car).random((laps, 2))
    rel.setflags(write=False)
    trig.setflags(write=False)
    return RandomInputs(z, u, rel, trig, _independent_periods(config), pit_z, pit_u, **wx)


def _pick(values: tuple, u: float):
    return values[min(int(u * len(values)), len(values) - 1)]


def weather_path(config: RaceConfig, rnd: RandomInputs) -> tuple[np.ndarray, np.ndarray]:
    """(rain on each lap (L,), wetness at the start of each lap and after the last (L + 1,)). Exogenous: it does
    not depend on the race, so it is drawn before the laps are run."""
    w, laps = config.weather, config.n_laps
    forced = {l for lap1, n in w.forced_rain for l in range(lap1 - 1, min(laps, lap1 - 1 + n))}
    rain = np.zeros(laps, dtype=bool)
    prev = False
    for l in range(laps):
        p = float(w.rain_prob[l])
        q = p if l == 0 else (p + w.persistence * (1.0 - p) if prev else p * (1.0 - w.persistence))
        rain[l] = bool(rnd.weather_u[l] < q) or l in forced
        prev = bool(rain[l])
    rate = float(_pick(w.wet_rates, float(rnd.weather_pick[0])))
    wet = np.empty(laps + 1)
    wet[0] = float(_pick(w.start_wetness, float(rnd.weather_pick[1])))
    for l in range(laps):
        wet[l + 1] = min(1.0, max(0.0, wet[l] + rate if rain[l] else wet[l] - w.dry_rate))
    return rain, wet


@dataclass
class _Run:
    start: np.ndarray        # (n, L) time each lap started (the previous crossing)
    cross: np.ndarray        # (n, L) time each lap ended
    free: np.ndarray         # (n, L) when the car would have crossed without traffic
    compound: np.ndarray     # (n, L) int
    age: np.ndarray          # (n, L) float
    fuel: np.ndarray         # (n, L)
    pit_in: np.ndarray       # (n, L) bool
    components: dict         # name -> (n, L)
    passes: list             # (lap index, attacker, defender)
    flag_time: float
    soc: np.ndarray          # (n, L) state of charge at the start of the lap (NaN without energy)
    recharge: np.ndarray     # (n, L)
    mode: np.ndarray         # (n, L) mode run
    overtake: np.ndarray     # (n, L) bool
    track: np.ndarray        # (L,) track status
    stopped_at: np.ndarray   # (n,) lap index the car did not complete (-1: ran to the end; 0 with dns: did not start)
    dns: np.ndarray          # (n,) bool
    tyre_changes: list       # (lap index, car, compound before, compound after) at a red flag
    rain: np.ndarray | None = None      # (L,) with weather
    wetness: np.ndarray | None = None   # (L + 1,) with weather


def _pass_probability(p_max: float, k: float, threshold: float, advantage: float) -> float:
    x = -k * (advantage - threshold)
    if x > 700.0:  # exp would overflow; the probability is zero to machine precision
        return 0.0
    return p_max / (1.0 + math.exp(x))


def _stationary(config: RaceConfig, rnd: RandomInputs, lap: int, pitting: np.ndarray, t_prev: np.ndarray) -> np.ndarray:
    """Stationary time of each car stopping on this lap: its median, spread and rare delay, plus any wait
    behind a teammate in the box (D-052). 0 for a car that does not stop."""
    pit = config.pit
    if not pitting.any():
        return np.zeros(pitting.size)
    stat = np.where(pitting, pit.stationary_s, 0.0)
    if pit.random:
        spread = np.exp(pit.stationary_log_sd * rnd.pit_z[:, lap])
        delay = np.zeros_like(stat)
        if pit.delay_prob > 0:
            hit = rnd.pit_u[:, lap, 0] < pit.delay_prob
            which = np.minimum((rnd.pit_u[:, lap, 1] * len(pit.delay_s)).astype(np.int64), len(pit.delay_s) - 1)
            delay = np.where(hit, np.asarray(pit.delay_s)[which], 0.0)
        stat = np.where(pitting, pit.stationary_s * spread + delay, 0.0)
    if pit.queue_buffer_s is not None and pitting.sum() > 1:
        team = config.cars.team_index
        for t in np.unique(team[pitting]).tolist():
            cars = np.flatnonzero(pitting & (team == t))
            if cars.size < 2:
                continue
            cars = cars[np.lexsort((cars, t_prev[cars]))]          # in the order they arrive
            free_at = t_prev[cars[0]] + stat[cars[0]]               # when the box is free again, in lap-start time
            for i in cars[1:].tolist():
                wait = max(0.0, free_at + pit.queue_buffer_s - t_prev[i])
                stat[i] += wait
                free_at = t_prev[i] + stat[i]
    return stat


def _decide_stops(config: RaceConfig, lap_no: int, status: int, alive: np.ndarray, remaining: list,
                  stint_laps: np.ndarray, age: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Which cars pit at the end of this lap, onto which compound, and whether that uses up a planned stop
    (models.race.PolicyConfig, rules 1 to 4). Without a policy, exactly the planned stops."""
    n = config.cars.n
    pitting = np.zeros(n, dtype=bool)
    planned = np.zeros(n, dtype=bool)
    new = np.full(n, -1, dtype=np.int64)
    if status not in (SAFETY_CAR, VSC):          # rules 2 to 4 need a neutralisation: only a due stop counts
        for i in alive.nonzero()[0].tolist():
            if remaining[i] and remaining[i][0][0] <= lap_no:
                pitting[i], planned[i], new[i] = True, True, remaining[i][0][1]
        return pitting, new, planned
    for i in alive.nonzero()[0].tolist():
        pol = config.policy_of(i)
        contingency = pol is not None and lap_no < config.n_laps
        nxt = remaining[i][0] if remaining[i] else None
        if nxt is not None and nxt[0] <= lap_no:
            pitting[i], planned[i], new[i] = True, True, nxt[1]
        elif not contingency:
            continue
        elif nxt is not None:
            if status == SAFETY_CAR and pol.sc_min_stint_laps is not None and stint_laps[i] + 1 >= pol.sc_min_stint_laps:
                pitting[i], planned[i], new[i] = True, True, nxt[1]
            elif status == VSC and pol.vsc_window_laps is not None and nxt[0] - lap_no <= pol.vsc_window_laps:
                pitting[i], planned[i], new[i] = True, True, nxt[1]
        elif (status == SAFETY_CAR and pol.late_compound >= 0 and config.n_laps - lap_no <= pol.late_laps_left
              and age[i] + 1 >= pol.late_min_age):
            pitting[i], new[i] = True, pol.late_compound
    return pitting, new, planned


def _weather_stops(config: RaceConfig, lap_no: int, alive: np.ndarray, remaining: list, compound: np.ndarray,
                   margin: np.ndarray, wet_next: float, pitting: np.ndarray, new: np.ndarray, planned: np.ndarray,
                   last_compound: list) -> None:
    """Change the stop decisions for the weather (models.race.WeatherConfig), in place."""
    w = config.weather
    fam = np.asarray(w.family)
    pen = w.penalty(np.arange(3), wet_next)
    best = int(np.argmin(pen))
    for i in np.flatnonzero(alive).tolist():
        f = int(fam[compound[i]])
        if f != SLICK and pitting[i]:              # planned stops wait while on intermediates or wets
            pitting[i], planned[i], new[i] = False, False, -1
        if lap_no >= config.n_laps:
            continue
        if pen[f] - pen[best] > margin[i]:
            pitting[i] = True
            if best == SLICK:
                if remaining[i]:
                    new[i], planned[i] = remaining[i][0][1], True
                else:
                    new[i], planned[i] = last_compound[i], False
            else:
                new[i], planned[i] = w.family_compound[best], False
        elif pitting[i] and f == SLICK and pen[int(fam[new[i]])] - pen[best] > margin[i]:
            new[i], planned[i] = w.family_compound[best], False     # a planned stop fits the right family


def _replan(stops: list, lap_no: int, config: RaceConfig, car: int) -> None:
    """After a stop on `lap_no`, move later planned stops so that each stint is at least the car's policy's
    minimum, never past the second-last lap."""
    pol = config.policy_of(car)
    if pol is None:
        return
    prev, m, last = lap_no, pol.min_stint_laps, config.n_laps - 1
    for k, (lap, comp) in enumerate(stops):
        lap = min(max(lap, prev + m), last)
        lap = max(lap, prev + 1)
        stops[k] = (lap, comp)
        prev = lap


def _red_change(config: RaceConfig, car: int) -> bool:
    pol = config.policy_of(car)
    return pol is not None and pol.red_flag_change


def _schedule(track: np.ndarray, code: int, start: int, length: int) -> None:
    """Mark laps start .. start + length - 1 with `code`, unless a stronger status is already there."""
    span = 1 if code == RED_FLAG else length
    for lap in range(max(0, start), min(track.size, start + span)):
        if _PRIORITY[code] > _PRIORITY[int(track[lap])]:
            track[lap] = code


def _run_laps(config: RaceConfig, rnd: RandomInputs, flag_time: float | None, last_stop: float | None = None) -> _Run:
    """One pass. With `flag_time`, cars that have taken the flag no longer race. `last_stop`: no car retires on a lap it
    started at or after this time (default: the flag)."""
    n, laps = config.cars.n, config.n_laps
    idx = np.arange(n)
    remaining = [list(plan.stops) for plan in config.plans]      # planned stops still to come: (lap, compound)
    stint_laps = np.zeros(n, dtype=np.int64)                      # laps run on the current set in this race
    hold = config.policy is not None and config.policy.hold_position     # team orders: race-wide
    team = config.cars.team_index.tolist()
    compound = np.array([plan.start_compound for plan in config.plans], dtype=np.int64)
    age = np.array([plan.start_tyre_age_laps for plan in config.plans], dtype=np.float64)
    fuel = config.fuel.start_kg.astype(np.float64)
    t_prev = config.cars.start_offset_s.astype(np.float64)
    order = np.lexsort((idx, config.cars.grid_position))
    wx = config.weather
    rain = wet = None
    if wx is not None:
        rain, wet = weather_path(config, rnd)
        fam = np.asarray(wx.family)
        margin = wx.switch_margin_s + wx.switch_margin_sd_s * rnd.margin_z
        last_compound = [plan.stops[-1][1] if plan.stops else plan.start_compound for plan in config.plans]
        pen0 = wx.penalty(np.arange(3), float(wet[0]))
        best0 = int(np.argmin(pen0))
        for i in range(n):
            if best0 != SLICK and pen0[int(fam[compound[i]])] - pen0[best0] > margin[i]:
                compound[i], age[i] = wx.family_compound[best0], 0.0      # starts on the right family

    pace, tyres, traffic = config.pace, config.tyres, config.traffic
    gap = traffic.min_gap_s
    p_max, k, threshold = traffic.overtake_p_max, traffic.overtake_steepness_per_s, traffic.overtake_threshold_s

    shape = (n, laps)
    # NaN until written: if every car stops, the laps after that are never run
    out = _Run(
        start=np.full(shape, np.nan), cross=np.full(shape, np.nan), free=np.full(shape, np.nan),
        compound=np.zeros(shape, dtype=np.int64), age=np.full(shape, np.nan), fuel=np.full(shape, np.nan),
        pit_in=np.zeros(shape, dtype=bool), components={c: np.full(shape, np.nan) for c in ATTRIBUTION_COMPONENTS},
        passes=[], flag_time=math.nan, soc=np.full(shape, np.nan), recharge=np.full(shape, np.nan),
        mode=np.zeros(shape), overtake=np.zeros(shape, dtype=bool), track=np.zeros(laps, dtype=np.int64),
        stopped_at=np.full(n, -1, dtype=np.int64), dns=np.zeros(n, dtype=bool), tyre_changes=[], rain=rain,
        wetness=wet,
    )
    comp = out.components
    comp["reference"][:] = pace.reference_lap_s
    comp["car"][:] = pace.car_offset_s[:, None]
    comp["driver"][:] = pace.driver_offset_s[:, None]
    comp["noise"][:] = pace.lap_noise_sd_s[:, None] * rnd.lap_noise_z
    base = pace.reference_lap_s + pace.car_offset_s + pace.driver_offset_s

    en = config.energy
    soc = en.start_soc_mj.astype(np.float64) if en is not None else np.full(n, np.nan)
    stint = np.zeros(n, dtype=np.int64)
    planned_modes = [plan.energy_modes for plan in config.plans]
    stint_changed, planned_mode = True, None
    bonus = en.overtake_pass_bonus if en is not None else 0.0

    inc = config.incidents
    alive = np.ones(n, dtype=bool)
    track = out.track
    if inc is not None:
        out.dns[:] = rnd.reliability_u[:, 0] < inc.dns_prob
        alive &= ~out.dns
        out.stopped_at[out.dns] = 0
        for code, start, length in rnd.independent:
            _schedule(track, code, start, length)
        for kind, lap1, length in inc.forced:
            _schedule(track, _KIND_CODE[kind], lap1 - 1, length)
        p_sc, p_vsc, p_red = inc.p_sc_given_retirement, inc.p_vsc_given_retirement, inc.p_red_given_retirement

    for lap in range(laps):
        lap_no = lap + 1
        # Retirements: a retiring car does not complete this lap. It may bring out a neutralisation next lap.
        if inc is not None:
            hazard = inc.lap1_hazard if lap == 0 else inc.hazard_per_lap
            if wx is not None and wx.hazard_factor != 1.0:
                hazard = np.clip(hazard * (1.0 + (wx.hazard_factor - 1.0) * float(wet[lap])), 0.0, 1.0)
            fails = alive & (rnd.reliability_u[:, lap + 1] < hazard)
            if flag_time is not None:
                fails &= t_prev < (flag_time if last_stop is None else last_stop)     # a car that has taken the flag no longer races
            for i in fails.nonzero()[0].tolist():
                alive[i] = False
                out.stopped_at[i] = lap
                kind_u, dur_u = rnd.trigger_u[i, lap]
                if kind_u < p_sc:
                    _schedule(track, SAFETY_CAR, lap + 1, inc.sc_laps[int(dur_u * len(inc.sc_laps))])
                elif kind_u < p_sc + p_vsc:
                    _schedule(track, VSC, lap + 1, inc.vsc_laps[int(dur_u * len(inc.vsc_laps))])
                elif kind_u < p_sc + p_vsc + p_red:
                    _schedule(track, RED_FLAG, lap + 1, 1)
            if not alive.any():
                break
        status = int(track[lap])
        after_neutral = lap >= 1 and int(track[lap - 1]) in (SAFETY_CAR, RED_FLAG)

        pitting, new_compound, planned = _decide_stops(config, lap_no, status, alive, remaining, stint_laps, age)
        c_comp = tyres.offset_s[idx, compound]
        low_grip = False
        if wx is not None:
            _weather_stops(config, lap_no, alive, remaining, compound, margin, float(wet[lap + 1]), pitting,
                           new_compound, planned, last_compound)
            c_comp = c_comp + wx.penalty(fam[compound], float(wet[lap]))
            low_grip = float(wet[lap]) >= wx.lgc_wetness
        if tyres.deg_table_s is None:
            c_deg = tyres.deg_s_per_lap[idx, compound] * age
        else:
            c_deg = tyres.deg_table_s[idx, compound, np.minimum(age.astype(np.int64), tyres.deg_table_s.shape[2] - 1)]
        c_fuel = config.fuel.time_per_kg_s * fuel
        lane = config.pit.lane_loss_s
        if inc is not None and status != GREEN:
            ratio = inc.vsc_ratio if status == VSC else inc.sc_ratio
            lane = max(0.0, lane - (ratio - 1.0) * inc.pit_bypass_s)       # cheaper stop: the field is slower
        c_lane = np.where(pitting, lane, 0.0)
        c_stat = _stationary(config, rnd, lap, pitting, t_prev)

        # Energy: the stint's mode, run as neutral when it would leave the state-of-charge window.
        if en is not None:
            if stint_changed:
                planned_mode = np.array([m[min(stint[i], len(m) - 1)] if m else 0 for i, m in enumerate(planned_modes)], dtype=np.int64)
                stint_changed = False
            mode = planned_mode
            delta = en.mode_delta_mj[idx, mode + 1]
            outside = (soc + delta < -1e-12) | (soc + delta > en.soc_window_mj + 1e-12)
            mode = np.where(outside, 0, mode)
            delta = en.mode_delta_mj[idx, mode + 1]
            c_energy = en.mode_time_s[idx, mode + 1]
            recharge = en.neutral_recharge_mj + np.maximum(delta, 0.0)
        else:
            mode = np.zeros(n, dtype=np.int64)
            delta = np.zeros(n)
            c_energy = np.zeros(n)
            recharge = np.full(n, np.nan)
        # Overtake: less than the detection gap behind the car ahead at the line (from lap 2 on), and not
        # under a Safety Car or red flag or on the lap after one.
        overtake = np.zeros(n, dtype=bool)
        if en is not None and lap >= 1 and status not in (SAFETY_CAR, RED_FLAG) and not after_neutral and not low_grip:
            running = order[alive[order]]
            ahead, behind = running[:-1], running[1:]
            overtake[behind] = (t_prev[behind] - t_prev[ahead]) < en.detection_gap_s

        clean = base + c_comp + c_deg + c_fuel + c_energy + comp["noise"][:, lap]
        free = t_prev + clean + c_lane + c_stat
        neutral_time = np.zeros(n)

        if status == GREEN:
            # Traffic: one pass through the cars in the order they started the lap (plain floats for speed).
            free_l, clean_l, start_l = free.tolist(), clean.tolist(), t_prev.tolist()
            cross_l = list(free_l)
            u_l, pit_l, ot_l, alive_l = rnd.overtake_u[:, lap].tolist(), pitting.tolist(), overtake.tolist(), alive.tolist()
            chain: list[int] = []
            for i in order.tolist():
                if pit_l[i] or not alive_l[i]:
                    continue
                if flag_time is not None and start_l[i] >= flag_time:
                    continue  # this car has already taken the chequered flag; it no longer races
                if not chain:
                    chain.append(i)
                    continue
                j = chain[-1]
                if free_l[i] >= cross_l[j] + gap:
                    chain.append(i)
                    continue
                if hold and team[i] == team[j]:            # team orders: hold position behind a teammate
                    cross_l[i] = cross_l[j] + gap
                    chain.append(i)
                    continue
                p = _pass_probability(p_max, k, threshold, clean_l[j] - clean_l[i])
                if bonus > 0.0 and ot_l[i]:
                    p = min(1.0, p + bonus)
                if u_l[i] < p:
                    floor = cross_l[chain[-2]] + gap if len(chain) >= 2 else -math.inf
                    cross_l[i] = max(free_l[i], floor)
                    cross_l[j] = max(cross_l[j], cross_l[i] + gap)
                    chain.insert(len(chain) - 1, i)
                    out.passes.append((lap, i, j))
                else:
                    cross_l[i] = cross_l[j] + gap
                    chain.append(i)
            cross = np.array(cross_l)
            traffic_time = cross - free
        else:
            cross = free.copy()
            field = float(np.median(clean[alive]))
            if status == VSC:
                # every car at the VSC pace: gaps are held
                lap_time = inc.vsc_ratio * field
                cross[alive] = t_prev[alive] + lap_time + c_lane[alive] + c_stat[alive]
            else:
                # Safety Car (a red-flag lap is run the same way): the first car at Safety Car pace, the others
                # closing up at catch-up pace until they are a queue gap behind; no passing
                prev = None
                for i in order.tolist():
                    if not alive[i]:
                        continue
                    if pitting[i]:
                        cross[i] = t_prev[i] + inc.sc_catchup_ratio * clean[i] + c_lane[i] + c_stat[i]
                        continue
                    if flag_time is not None and t_prev[i] >= flag_time:
                        continue
                    if prev is None:
                        c = t_prev[i] + inc.sc_ratio * field
                    else:
                        c = max(t_prev[i] + inc.sc_catchup_ratio * clean[i], prev + inc.sc_queue_gap_s)
                    cross[i] = c
                    prev = c
                if status == RED_FLAG:
                    # Suspension: the cars on the lead lap restart re-spaced, in their order at the line, so
                    # their gaps reset. A car that starts this lap after the leader has completed it is a lap
                    # or more down; it keeps its own time, so it stays laps down.
                    running = np.flatnonzero(alive)
                    first = float(cross[running].min())
                    lead = running[t_prev[running] < first]
                    ranked = lead[np.lexsort((lead, cross[lead]))]
                    cross[ranked] = first + inc.restart_gap_s * np.arange(ranked.size)
            neutral_time = np.where(alive, cross - free, 0.0)
            traffic_time = np.zeros(n)
        not_running = ~alive
        cross[not_running] = t_prev[not_running]
        free[not_running] = t_prev[not_running]

        out.start[:, lap] = t_prev
        out.cross[:, lap] = cross
        out.free[:, lap] = free
        out.compound[:, lap] = compound
        out.age[:, lap] = age
        out.fuel[:, lap] = fuel
        out.pit_in[:, lap] = pitting
        comp["tyre_compound"][:, lap] = c_comp
        comp["tyre_degradation"][:, lap] = c_deg
        comp["fuel"][:, lap] = c_fuel
        comp["energy"][:, lap] = c_energy
        comp["pit_lane"][:, lap] = c_lane
        comp["pit_stationary"][:, lap] = c_stat
        comp["traffic"][:, lap] = np.where(alive, traffic_time, 0.0)
        comp["neutralisation"][:, lap] = neutral_time
        out.soc[:, lap] = soc
        out.recharge[:, lap] = recharge
        out.mode[:, lap] = mode
        out.overtake[:, lap] = overtake & alive

        for i in planned.nonzero()[0].tolist():
            remaining[i].pop(0)
            _replan(remaining[i], lap_no, config, i)
        compound = np.where(pitting, new_compound, compound)
        age = np.where(pitting, 0.0, age + 1.0)
        stint_laps = np.where(pitting, 0, stint_laps + 1)
        stint = stint + planned
        stint_changed |= bool(planned.any())
        if status == RED_FLAG and (wx is not None or any(_red_change(config, i) for i in range(n))):
            # a free tyre change during the suspension (B5.14.4). With weather, a car on the wrong family changes
            # to the right one; with the policy rule, the others fit the next planned set, or a fresh one.
            best = wx.best_family(float(wet[lap + 1])) if wx is not None else SLICK
            for i in np.flatnonzero(alive & ~pitting).tolist():
                before = int(compound[i])
                wrong = wx is not None and int(fam[before]) != best
                if not wrong and not _red_change(config, i):
                    continue
                if wrong and best != SLICK:
                    compound[i] = wx.family_compound[best]
                elif remaining[i]:
                    compound[i] = remaining[i].pop(0)[1]
                    _replan(remaining[i], lap_no, config, i)
                    stint[i] += 1
                    stint_changed = True
                elif wrong:
                    compound[i] = last_compound[i]
                age[i], stint_laps[i] = 0.0, 0
                out.tyre_changes.append((lap, i, before, int(compound[i])))
        fuel = fuel - config.fuel.burn_kg_per_lap
        soc = soc + delta
        t_prev = cross
        order = np.lexsort((idx, cross))

    running = out.stopped_at < 0
    if running.any():
        out.flag_time = float(out.cross[running, laps - 1].min())
    else:                                   # every car stopped: the flag falls after the last crossing
        out.flag_time = float(np.nanmax(out.cross)) if np.isfinite(out.cross).any() else 0.0
    return out


def _contaminated(run: _Run) -> bool:
    """Did a car that had already taken the flag pass a car that was still racing?"""
    flag = run.flag_time
    return any(run.start[i, lap] >= flag and run.start[j, lap] < flag for lap, i, j in run.passes)


def _stopped_after_flag(run: _Run) -> bool:
    """Did a car retire on a lap it started after the chequered flag (a lapped car, already finished)?"""
    cars = np.flatnonzero((run.stopped_at >= 0) & ~run.dns)
    return any(run.start[i, run.stopped_at[i]] >= run.flag_time for i in cars.tolist())


def simulate_race(config: RaceConfig, rnd: RandomInputs | None = None) -> RaceResult:
    """Simulate one race. Pure and deterministic. `rnd` may pass in `draw_random_inputs(config)`, which does not
    depend on the plans or policies, so races that differ only in those can share it (Stage 6b)."""
    rnd = draw_random_inputs(config) if rnd is None else rnd
    run, given = _run_laps(config, rnd, flag_time=None), None
    for _ in range(3):
        if run.flag_time == given if given is not None else not (_contaminated(run) or _stopped_after_flag(run)):
            break
        # Rare: re-run with the flag time known, so cars that have finished stop interacting and cannot
        # retire. The leader's laps cannot depend on traffic from those cars. They can depend on such a car's
        # retirement: through the neutralisation it brought out, or through the Safety Car's pace, which is the
        # median of the cars running. Then the flag itself moves, and a car that started its last lap between
        # the two flag times would be taken for one that has finished. So the re-run repeats until the flag it
        # was given is the flag it finds (at most three times; the integrity checks confirm the result, D-061).
        given = run.flag_time
        run = _run_laps(config, rnd, flag_time=given)
    if given is not None and run.flag_time != given:
        # Two flag times lead to each other: a car that starts its last lap between them retires only if the flag is
        # the later one, and that retirement makes it the earlier one. It finishes the lap instead, so the later holds.
        run = _run_laps(config, rnd, flag_time=max(given, run.flag_time), last_stop=min(given, run.flag_time))
    result = _assemble(config, run)
    return replace(result, integrity=check_integrity(config, result))


def _assemble(config: RaceConfig, run: _Run) -> RaceResult:
    n, laps = config.cars.n, config.n_laps
    flag = run.flag_time
    lap_index = np.arange(laps)[None, :]
    stopped = run.stopped_at[:, None]
    completed = run.start < flag
    completed[:, 0] = True          # every car that starts the race completes lap 1, unless it stops on it
    completed &= (stopped < 0) | (lap_index < stopped)
    laps_done = completed.sum(axis=1)

    def masked(values: np.ndarray, dtype=np.float64) -> np.ndarray:
        arr = np.where(completed, values, np.nan).astype(dtype)
        arr.setflags(write=False)
        return arr

    lap_time = masked(run.cross - run.start)
    sectors = lap_time[:, :, None] * config.pace.sector_fraction[None, None, :]
    sectors.setflags(write=False)
    cumulative = masked(run.cross)

    # in order of crossing the line, then of car index; cars that did not complete the lap sort last and are blanked
    at_line = np.where(completed, run.cross, np.inf)
    position = np.empty((n, laps))
    np.put_along_axis(position, np.argsort(at_line, axis=0, kind="stable"), np.arange(1.0, n + 1)[:, None], axis=0)
    position[~completed] = np.nan
    gap = np.where(completed, run.cross, np.nan) - at_line.min(axis=0)
    position.setflags(write=False)
    gap.setflags(write=False)

    pit_in = run.pit_in & completed
    pit_out = np.zeros_like(pit_in)
    pit_out[:, 1:] = pit_in[:, :-1]
    pit_out &= completed
    in_traffic = (run.components["traffic"] > 1e-12) & completed
    for arr in (completed, pit_in, pit_out, in_traffic):
        arr.setflags(write=False)

    overtake = run.overtake & completed
    overtake.setflags(write=False)
    table = LapTable(
        completed=completed, lap_time_s=lap_time, sector_time_s=sectors, cumulative_time_s=cumulative,
        position=position, gap_to_leader_s=gap, compound=masked(run.compound), tyre_age_laps=masked(run.age),
        fuel_kg=masked(run.fuel), pit_in=pit_in, pit_out=pit_out, in_traffic=in_traffic,
        soc_mj=masked(run.soc), recharge_mj=masked(run.recharge), energy_mode=masked(run.mode), overtake=overtake,
    )
    attribution = {name: masked(values) for name, values in run.components.items()}

    # Events.
    compounds = config.tyres.compounds
    events: list[RaceEvent] = [RaceEvent(lap=0, race_time_s=0.0, kind="START", detail=f"{n} cars")]
    for i in range(n):
        for lap in pit_in[i].nonzero()[0].tolist():
            before = compounds[run.compound[i, lap]]
            after = compounds[run.compound[i, lap + 1]] if lap + 1 < laps else before
            events.append(RaceEvent(lap + 1, float(run.cross[i, lap]), "PIT_STOP", i, None, f"{before}->{after}"))
    for lap, i, j in run.passes:
        if completed[i, lap] and completed[j, lap]:
            events.append(RaceEvent(lap + 1, float(run.cross[i, lap]), "OVERTAKE", i, j, ""))
    for lap, i, before, after in run.tyre_changes:
        if completed[i, lap]:
            events.append(RaceEvent(lap + 1, float(run.cross[i, lap]), "TYRE_CHANGE", i, None,
                                    f"{compounds[before]}->{compounds[after]} under the red flag"))
    for i in np.flatnonzero(run.dns).tolist():
        events.append(RaceEvent(0, 0.0, "DNS", i, None, "did not start"))
    for i in np.flatnonzero((run.stopped_at >= 0) & ~run.dns).tolist():
        stop = int(run.stopped_at[i])
        t = float(run.start[i, stop])
        events.append(RaceEvent(stop + 1, t, "RETIREMENT", i, None, f"stopped on lap {stop + 1}"))
    track = run.track.copy()
    for lap in range(laps):
        s, before = int(track[lap]), int(track[lap - 1]) if lap else GREEN
        if s == before:
            continue
        live = run.start[(run.stopped_at < 0) | (lap < run.stopped_at), lap]      # cars still running
        t = float(np.nanmin(live)) if np.isfinite(live).any() else 0.0
        if before in (SAFETY_CAR, VSC):
            events.append(RaceEvent(lap + 1, t, f"{TRACK_STATUS_NAMES[before]}_END", None, None, ""))
        if s != GREEN:
            events.append(RaceEvent(lap + 1, t, f"{TRACK_STATUS_NAMES[s]}_START" if s != RED_FLAG else "RED_FLAG",
                                    None, None, ""))

    # Classification (B2.5.5): laps completed, then order of crossing the line. A car that retired is
    # classified if it covered at least the required share of the winner's laps.
    total = np.array([run.cross[i, laps_done[i] - 1] if laps_done[i] > 0 else np.nan for i in range(n)])
    winner_laps = int(laps_done.max())
    min_laps = math.floor(config.rules.classification_share * winner_laps)
    dry = config.tyres.is_dry
    status = [""] * n
    stopped_cars = (run.stopped_at >= 0)
    for i in range(n):
        if run.dns[i]:
            status[i] = DNS
            continue
        if stopped_cars[i]:
            status[i] = RETIRED
            continue
        ran = {int(c) for c in run.compound[i, completed[i]].tolist()}
        used = {c for c in ran if dry[c]}
        wet_tyres = any(not dry[c] for c in ran)               # B6.3.6: the rule does not bind such a car
        if not wet_tyres and len(used) < config.rules.dry_specs_required:
            status[i] = DSQ
            events.append(RaceEvent(int(laps_done[i]), float(total[i]), "TYRE_RULE_BREACH", i, None,
                                    f"used {len(used)} dry specification(s), {config.rules.dry_specs_required} required"))
        elif laps_done[i] < min_laps:
            status[i] = NOT_CLASSIFIED
        else:
            status[i] = FINISHED if laps_done[i] == winner_laps else LAPPED
    classified = np.array([s in (FINISHED, LAPPED) or (s == RETIRED and laps_done[i] >= max(min_laps, 1))
                           for i, s in enumerate(status)])
    cars = np.flatnonzero(classified)
    ranked = cars[np.lexsort((cars, total[cars], -laps_done[cars]))]
    pos = np.full(n, np.nan)
    pos[ranked] = np.arange(1, len(ranked) + 1)
    points = np.zeros(n)
    table_pts = config.rules.points
    for rank, car in enumerate(ranked.tolist()):
        if rank < len(table_pts):
            points[car] = table_pts[rank]
    running = np.flatnonzero(~stopped_cars)
    leader = int(running[np.argmin(run.cross[running, laps - 1])]) if running.size else 0
    events.append(RaceEvent(laps, flag, "FINISH", leader, None, "chequered flag"))
    if run.rain is not None:
        lgc = config.weather.lgc_wetness
        for lap in range(laps):
            live = run.start[(run.stopped_at < 0) | (lap < run.stopped_at), lap]
            t = float(np.nanmin(live)) if np.isfinite(live).any() else 0.0
            was_rain, was_low = (bool(run.rain[lap - 1]), run.wetness[lap - 1] >= lgc) if lap else (False, False)
            if bool(run.rain[lap]) != was_rain:
                events.append(RaceEvent(lap + 1, t, "RAIN_START" if run.rain[lap] else "RAIN_END", None, None,
                                        f"wetness {run.wetness[lap]:.2f}"))
            low = run.wetness[lap] >= lgc
            if low != was_low:
                events.append(RaceEvent(lap + 1, t, "LOW_GRIP_ON" if low else "LOW_GRIP_OFF", None, None,
                                        f"wetness {run.wetness[lap]:.2f}"))
    order = {"START": 0, "DNS": 1, "SC_START": 2, "VSC_START": 2, "RED_FLAG": 2, "RAIN_START": 2, "RAIN_END": 2,
             "LOW_GRIP_ON": 2, "LOW_GRIP_OFF": 2, "SC_END": 3, "VSC_END": 3,
             "RETIREMENT": 4, "OVERTAKE": 5, "PIT_STOP": 6, "TYRE_CHANGE": 6, "TYRE_RULE_BREACH": 7, "FINISH": 8}
    events.sort(key=lambda e: (e.race_time_s, e.lap, order[e.kind], -1 if e.car_index is None else e.car_index))

    arrays = []
    for arr in (pos, classified, laps_done, total, np.zeros(n), points):
        arr = np.array(arr, copy=True)
        arr.setflags(write=False)
        arrays.append(arr)
    classification = Classification(
        position=arrays[0], classified=arrays[1], finish_status=tuple(status), laps_completed=arrays[2],
        total_time_s=arrays[3], time_penalties_s=arrays[4], points=arrays[5],
    )
    track.setflags(write=False)
    return RaceResult(
        event_id=config.event_id, master_seed=config.master_seed, simulation_index=config.simulation_index,
        car_ids=config.cars.car_ids, compounds=compounds, n_laps=laps, classification=classification,
        laps=table, attribution=attribution, events=tuple(events),
        track_status=track if config.incidents is not None else None,
        wetness=_frozen(run.wetness[:laps]) if run.wetness is not None else None,
        rain=_frozen(run.rain) if run.rain is not None else None,
    )


def _frozen(arr: np.ndarray) -> np.ndarray:
    out = np.array(arr, copy=True)
    out.setflags(write=False)
    return out
