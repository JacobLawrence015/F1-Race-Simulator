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

Not modelled yet (later stages): sectors and segments beyond a fixed split of the lap, warm-up, track
evolution, Safety Car, VSC, red flags, incidents, failures, weather, pit-stop variation, strategy policies
and team orders.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, replace

import numpy as np

from f1sim.engine.integrity import check_integrity
from f1sim.models.race import (
    ATTRIBUTION_COMPONENTS, DSQ, FINISHED, LAPPED, NOT_CLASSIFIED,
    Classification, LapTable, RaceConfig, RaceEvent, RaceResult,
)
from f1sim.models.seeding import Purpose, generator


@dataclass(frozen=True, eq=False)
class RandomInputs:
    """All random numbers one race uses, drawn up front from per-car streams."""

    lap_noise_z: np.ndarray   # (n, L) standard normal, purpose LAP_NOISE
    overtake_u: np.ndarray    # (n, L) uniform on [0, 1), purpose OVERTAKE; used when the car attacks


def draw_random_inputs(config: RaceConfig) -> RandomInputs:
    n, laps = config.cars.n, config.n_laps
    z = np.empty((n, laps))
    u = np.empty((n, laps))
    for car in range(n):
        z[car] = generator(config.master_seed, config.simulation_index, Purpose.LAP_NOISE, car).standard_normal(laps)
        u[car] = generator(config.master_seed, config.simulation_index, Purpose.OVERTAKE, car).random(laps)
    z.setflags(write=False)
    u.setflags(write=False)
    return RandomInputs(z, u)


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


def _pass_probability(p_max: float, k: float, threshold: float, advantage: float) -> float:
    x = -k * (advantage - threshold)
    if x > 700.0:  # exp would overflow; the probability is zero to machine precision
        return 0.0
    return p_max / (1.0 + math.exp(x))


def _run_laps(config: RaceConfig, rnd: RandomInputs, flag_time: float | None) -> _Run:
    n, laps = config.cars.n, config.n_laps
    idx = np.arange(n)
    stop_at = [dict(plan.stops) for plan in config.plans]
    compound = np.array([plan.start_compound for plan in config.plans], dtype=np.int64)
    age = np.array([plan.start_tyre_age_laps for plan in config.plans], dtype=np.float64)
    fuel = config.fuel.start_kg.astype(np.float64)
    t_prev = config.cars.start_offset_s.astype(np.float64)
    order = np.lexsort((idx, config.cars.grid_position))

    pace, tyres, traffic = config.pace, config.tyres, config.traffic
    gap = traffic.min_gap_s
    p_max, k, threshold = traffic.overtake_p_max, traffic.overtake_steepness_per_s, traffic.overtake_threshold_s

    shape = (n, laps)
    out = _Run(
        start=np.empty(shape), cross=np.empty(shape), free=np.empty(shape),
        compound=np.empty(shape, dtype=np.int64), age=np.empty(shape), fuel=np.empty(shape),
        pit_in=np.zeros(shape, dtype=bool), components={c: np.empty(shape) for c in ATTRIBUTION_COMPONENTS},
        passes=[], flag_time=math.nan, soc=np.full(shape, np.nan), recharge=np.full(shape, np.nan),
        mode=np.zeros(shape), overtake=np.zeros(shape, dtype=bool),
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
    bonus = en.overtake_pass_bonus if en is not None else 0.0

    for lap in range(laps):
        lap_no = lap + 1
        pitting = np.array([lap_no in stops for stops in stop_at], dtype=bool)
        c_comp = tyres.offset_s[idx, compound]
        if tyres.deg_table_s is None:
            c_deg = tyres.deg_s_per_lap[idx, compound] * age
        else:
            c_deg = tyres.deg_table_s[idx, compound, np.minimum(age.astype(np.int64), tyres.deg_table_s.shape[2] - 1)]
        c_fuel = config.fuel.time_per_kg_s * fuel
        c_lane = np.where(pitting, config.pit.lane_loss_s, 0.0)
        c_stat = np.where(pitting, config.pit.stationary_s, 0.0)

        # Energy: the stint's mode, run as neutral when it would leave the state-of-charge window.
        mode = np.array([m[stint[i]] if m else 0 for i, m in enumerate(planned_modes)], dtype=np.int64)
        if en is not None:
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
        # Overtake: less than the detection gap behind the car ahead at the line (from lap 2 on).
        overtake = np.zeros(n, dtype=bool)
        if en is not None and lap >= 1:
            ahead = order[:-1]
            behind = order[1:]
            overtake[behind] = (t_prev[behind] - t_prev[ahead]) < en.detection_gap_s

        clean = base + c_comp + c_deg + c_fuel + c_energy + comp["noise"][:, lap]
        free = t_prev + clean + c_lane + c_stat

        # Traffic: one pass through the cars in the order they started the lap (plain floats for speed).
        free_l, clean_l, start_l = free.tolist(), clean.tolist(), t_prev.tolist()
        cross_l = list(free_l)
        u_l, pit_l, ot_l = rnd.overtake_u[:, lap].tolist(), pitting.tolist(), overtake.tolist()
        chain: list[int] = []
        for i in order.tolist():
            if pit_l[i]:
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
        comp["traffic"][:, lap] = cross - free
        out.soc[:, lap] = soc
        out.recharge[:, lap] = recharge
        out.mode[:, lap] = mode
        out.overtake[:, lap] = overtake

        if pitting.any():
            new = np.array([stop_at[i].get(lap_no, compound[i]) for i in range(n)], dtype=np.int64)
            compound = np.where(pitting, new, compound)
        age = np.where(pitting, 0.0, age + 1.0)
        fuel = fuel - config.fuel.burn_kg_per_lap
        soc = soc + delta
        stint = stint + pitting
        t_prev = cross
        order = np.lexsort((idx, cross))

    out.flag_time = float(out.cross[:, laps - 1].min())
    return out


def _contaminated(run: _Run) -> bool:
    """Did a car that had already taken the flag pass a car that was still racing?"""
    flag = run.flag_time
    return any(run.start[i, lap] >= flag and run.start[j, lap] < flag for lap, i, j in run.passes)


def simulate_race(config: RaceConfig) -> RaceResult:
    """Simulate one race. Pure and deterministic."""
    rnd = draw_random_inputs(config)
    run = _run_laps(config, rnd, flag_time=None)
    if _contaminated(run):
        # Rare: re-run with the flag time known, so cars that have finished stop interacting. The leader's
        # laps cannot depend on those cars, so the flag time is unchanged (integrity check 4 confirms).
        run = _run_laps(config, rnd, flag_time=run.flag_time)
    result = _assemble(config, run)
    return replace(result, integrity=check_integrity(config, result))


def _assemble(config: RaceConfig, run: _Run) -> RaceResult:
    n, laps = config.cars.n, config.n_laps
    flag = run.flag_time
    completed = run.start < flag
    completed[:, 0] = True  # every car completes lap 1 (Stage 1 has no retirements or non-starters)
    laps_done = completed.sum(axis=1)

    def masked(values: np.ndarray, dtype=np.float64) -> np.ndarray:
        arr = np.where(completed, values, np.nan).astype(dtype)
        arr.setflags(write=False)
        return arr

    lap_time = masked(run.cross - run.start)
    sectors = lap_time[:, :, None] * config.pace.sector_fraction[None, None, :]
    sectors.setflags(write=False)
    cumulative = masked(run.cross)

    position = np.full((n, laps), np.nan)
    gap = np.full((n, laps), np.nan)
    for lap in range(laps):
        cars = np.flatnonzero(completed[:, lap])
        ranked = cars[np.lexsort((cars, run.cross[cars, lap]))]
        position[ranked, lap] = np.arange(1, len(ranked) + 1)
        gap[cars, lap] = run.cross[cars, lap] - run.cross[ranked[0], lap]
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
        for lap in np.flatnonzero(pit_in[i]).tolist():
            before = compounds[run.compound[i, lap]]
            after = compounds[run.compound[i, lap + 1]]
            events.append(RaceEvent(lap + 1, float(run.cross[i, lap]), "PIT_STOP", i, None, f"{before}->{after}"))
    for lap, i, j in run.passes:
        if completed[i, lap] and completed[j, lap]:
            events.append(RaceEvent(lap + 1, float(run.cross[i, lap]), "OVERTAKE", i, j, ""))

    # Classification (B2.5.5): laps completed, then order of crossing the line.
    total = run.cross[np.arange(n), laps_done - 1]
    winner_laps = int(laps_done.max())
    min_laps = math.floor(config.rules.classification_share * winner_laps)
    dry = config.tyres.is_dry
    status = [""] * n
    for i in range(n):
        used = {int(c) for c in run.compound[i, completed[i]].tolist() if dry[int(c)]}
        if len(used) < config.rules.dry_specs_required:
            status[i] = DSQ
            events.append(RaceEvent(int(laps_done[i]), float(total[i]), "TYRE_RULE_BREACH", i, None,
                                    f"used {len(used)} dry specification(s), {config.rules.dry_specs_required} required"))
        elif laps_done[i] < min_laps:
            status[i] = NOT_CLASSIFIED
        else:
            status[i] = FINISHED if laps_done[i] == winner_laps else LAPPED
    classified = np.array([s in (FINISHED, LAPPED) for s in status])
    cars = np.flatnonzero(classified)
    ranked = cars[np.lexsort((cars, total[cars], -laps_done[cars]))]
    pos = np.full(n, np.nan)
    pos[ranked] = np.arange(1, len(ranked) + 1)
    points = np.zeros(n)
    table_pts = config.rules.points
    for rank, car in enumerate(ranked.tolist()):
        if rank < len(table_pts):
            points[car] = table_pts[rank]
    leader = int(np.argmin(run.cross[:, laps - 1]))
    events.append(RaceEvent(laps, flag, "FINISH", leader, None, "chequered flag"))
    order = {"START": 0, "OVERTAKE": 1, "PIT_STOP": 2, "TYRE_RULE_BREACH": 3, "FINISH": 4}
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
    return RaceResult(
        event_id=config.event_id, master_seed=config.master_seed, simulation_index=config.simulation_index,
        car_ids=config.cars.car_ids, compounds=compounds, n_laps=laps, classification=classification,
        laps=table, attribution=attribution, events=tuple(events),
    )
