"""Race management (component D): template + engine values -> RaceConfig.

This is the only place where parameter names are mapped onto engine arrays. A parameter the engine
needs but the resolved set lacks (or holds as missing) raises MissingDataError naming it; nothing is
replaced by zero.

Parameter names used in Stage 1 (`<team>` is a team_id, `<driver>` a driver_id, `<ROLE>` a compound):

    circuit.lap_length_m, circuit.sector_fraction, pace.reference_lap_s,
    pace.car_offset_s.<team>, pace.driver_offset_s.<driver>, pace.lap_noise_sd_s.<driver>,
    tyre.<ROLE>.offset_s, tyre.<ROLE>.deg_s_per_lap, tyre.deg_multiplier.<team>,
    fuel.start_mass_kg, fuel.burn_kg_per_lap, fuel.time_per_kg_s,
    pit.lane_loss_s, pit.stationary_s.<team>,
    traffic.min_gap_s, overtake.p_max, overtake.steepness_per_s, overtake.threshold_s,
    start.grid_slot_gap_s,
    reg.points_full_distance, reg.classification_min_share, reg.dry_specs_required

Optional, Stage 4 (D-044): `tyre.<ROLE>.deg_form` (a curve form from `models.tyre_curves`) and
`tyre.<ROLE>.deg_coefs` (its coefficients). When every compound has both, degradation is a table:
curve(age) x `tyre.deg_multiplier.<team>`, for ages 0 .. laps + 40. `tyre.<ROLE>.deg_s_per_lap` is not
read in that case.

Energy, Stage 4c (D-048): when `energy.start_soc_mj` is present, the engine models energy from
`reg.es_soc_window`, `reg.recharge_limit_base`, `reg.recharge_extra_overtake`, `energy.start_soc_mj`,
`energy.save_mj_per_lap`, `energy.save_time_s`, `energy.attack_mj_per_lap`, `energy.attack_time_s`,
`overtake.detection_gap_s` and `overtake.pass_bonus`. Neutral recharge is set to the Recharge limit minus
what a save stores, so a save is exactly at the limit.

Incidents, Stage 5a (D-050): when `incident.lap1_hazard` is present, the engine models non-starts,
retirements and neutralisations from `incident.hazard_per_lap.<team>` (clipped to [0, 1], since a drawn
value can fall outside), `incident.lap1_hazard`, `incident.dns_prob`, `incident.p_given_retirement.<KIND>`
and `incident.rate_per_race.<KIND>` for SC, VSC and RED, `incident.sc_laps`, `incident.vsc_laps`,
`incident.sc_ratio`, `incident.vsc_ratio`, `incident.sc_catchup_ratio`, `incident.sc_queue_gap_s`,
`incident.restart_gap_s` and `incident.pit_bypass_s`.

Pit stops, Stage 5b (D-052), each optional: `pit.stationary_log_sd` (spread around the median
`pit.stationary_s.<team>`), `pit.delay_prob` with `pit.delay_s` (a rare delay drawn from the list), and
`pit.queue_buffer_s` (double stacks queue; absent: no queue).
"""
from __future__ import annotations

import numpy as np

from f1sim.errors import ConfigError
from f1sim.models.params import EngineValues
from f1sim.models.tyre_curves import curve_value
from f1sim.models.race import (
    CarPlan, CarsConfig, EnergyConfig, FuelConfig, IncidentConfig, PaceConfig, PitConfig, RaceConfig, RulesConfig,
    TrafficConfig, TyreConfig,
)
from f1sim.models.template import RaceTemplate


def build_race_config(template: RaceTemplate, values: EngineValues, master_seed: int,
                      simulation_index: int) -> RaceConfig:
    entries = template.entries
    n = len(entries)
    teams = sorted({e.team_id for e in entries})
    team_index = [teams.index(e.team_id) for e in entries]
    grid_pos = {car_id: pos for pos, car_id in enumerate(template.grid, start=1)}
    grid = [grid_pos[e.car_id] for e in entries]
    slot_gap = float(values["start.grid_slot_gap_s"])
    if slot_gap < 0:
        raise ConfigError("start.grid_slot_gap_s must be >= 0")

    compounds = template.compounds
    comp_index = {c: k for k, c in enumerate(compounds)}
    offset = [[float(values[f"tyre.{c}.offset_s"]) for c in compounds]] * n
    table = None
    if all(f"tyre.{c}.deg_form" in values for c in compounds):
        ages = np.arange(template.n_laps + 41, dtype=float)
        curves = [curve_value(ages, str(values[f"tyre.{c}.deg_form"]), values[f"tyre.{c}.deg_coefs"]) for c in compounds]
        mult = [float(values[f"tyre.deg_multiplier.{e.team_id}"]) for e in entries]
        table = np.array([[m * curve for curve in curves] for m in mult])
        deg = [[0.0] * len(compounds)] * n
    else:
        deg = [[float(values[f"tyre.{c}.deg_s_per_lap"]) * float(values[f"tyre.deg_multiplier.{e.team_id}"])
                for c in compounds] for e in entries]

    plans = []
    for spec in template.strategies:
        stints = spec.stints
        stops = tuple((stints[i].end_lap, comp_index[stints[i + 1].compound]) for i in range(len(stints) - 1))
        plans.append(CarPlan(comp_index[stints[0].compound], spec.start_tyre_age_laps, stops))

    points = values["reg.points_full_distance"]
    if not isinstance(points, tuple):
        raise ConfigError("reg.points_full_distance must be a list of points")

    energy = None
    if "energy.start_soc_mj" in values:
        save, attack = float(values["energy.save_mj_per_lap"]), float(values["energy.attack_mj_per_lap"])
        limit = float(values["reg.recharge_limit_base"])
        energy = EnergyConfig(
            soc_window_mj=float(values["reg.es_soc_window"]),
            start_soc_mj=[float(values["energy.start_soc_mj"])] * n,
            recharge_limit_mj=limit,
            overtake_extra_mj=float(values["reg.recharge_extra_overtake"]),
            neutral_recharge_mj=limit - save,
            mode_delta_mj=[[save, 0.0, -attack]] * n,
            mode_time_s=[[float(values["energy.save_time_s"]), 0.0, -float(values["energy.attack_time_s"])]] * n,
            detection_gap_s=float(values["overtake.detection_gap_s"]),
            overtake_pass_bonus=float(values["overtake.pass_bonus"]),
        )

    incidents = incident_config(template, values) if "incident.lap1_hazard" in values else None

    return RaceConfig(
        event_id=template.event_id,
        n_laps=template.n_laps,
        lap_length_m=float(values["circuit.lap_length_m"]),
        master_seed=master_seed,
        simulation_index=simulation_index,
        cars=CarsConfig(
            car_ids=template.car_ids, team_index=team_index, grid_position=grid,
            start_offset_s=[slot_gap * (g - 1) for g in grid],
        ),
        pace=PaceConfig(
            reference_lap_s=float(values["pace.reference_lap_s"]),
            sector_fraction=values["circuit.sector_fraction"],
            car_offset_s=[float(values[f"pace.car_offset_s.{e.team_id}"]) for e in entries],
            driver_offset_s=[float(values[f"pace.driver_offset_s.{e.driver_id}"]) for e in entries],
            lap_noise_sd_s=[float(values[f"pace.lap_noise_sd_s.{e.driver_id}"]) for e in entries],
        ),
        tyres=TyreConfig(compounds=compounds, is_dry=template.compound_is_dry, offset_s=offset, deg_s_per_lap=deg,
                         deg_table_s=table),
        fuel=FuelConfig(
            start_kg=[float(values["fuel.start_mass_kg"])] * n,
            burn_kg_per_lap=[float(values["fuel.burn_kg_per_lap"])] * n,
            time_per_kg_s=[float(values["fuel.time_per_kg_s"])] * n,
        ),
        pit=PitConfig(
            lane_loss_s=float(values["pit.lane_loss_s"]),
            stationary_s=[float(values[f"pit.stationary_s.{e.team_id}"]) for e in entries],
            stationary_log_sd=float(values["pit.stationary_log_sd"]) if "pit.stationary_log_sd" in values else 0.0,
            delay_prob=float(values["pit.delay_prob"]) if "pit.delay_prob" in values else 0.0,
            delay_s=_floats(values["pit.delay_s"]) if "pit.delay_s" in values else (),
            queue_buffer_s=float(values["pit.queue_buffer_s"]) if "pit.queue_buffer_s" in values else None,
        ),
        traffic=TrafficConfig(
            min_gap_s=float(values["traffic.min_gap_s"]),
            overtake_p_max=float(values["overtake.p_max"]),
            overtake_steepness_per_s=float(values["overtake.steepness_per_s"]),
            overtake_threshold_s=float(values["overtake.threshold_s"]),
        ),
        rules=RulesConfig(
            points=points,
            classification_share=float(values["reg.classification_min_share"]),
            dry_specs_required=int(values["reg.dry_specs_required"]),
        ),
        plans=tuple(plans),
        energy=energy,
        incidents=incidents,
    )


def _floats(raw) -> tuple[float, ...]:
    return tuple(float(x) for x in (raw if isinstance(raw, tuple) else (raw,)))


def incident_config(template: RaceTemplate, values: EngineValues) -> IncidentConfig:
    n = len(template.entries)

    def prob(name: str) -> float:
        return min(1.0, max(0.0, float(values[name])))

    def laps(name: str) -> tuple[int, ...]:
        raw = values[name]
        return tuple(int(x) for x in (raw if isinstance(raw, tuple) else (raw,)))

    return IncidentConfig(
        hazard_per_lap=[prob(f"incident.hazard_per_lap.{e.team_id}") for e in template.entries],
        lap1_hazard=[prob("incident.lap1_hazard")] * n,
        dns_prob=[prob("incident.dns_prob")] * n,
        p_sc_given_retirement=float(values["incident.p_given_retirement.SC"]),
        p_vsc_given_retirement=float(values["incident.p_given_retirement.VSC"]),
        p_red_given_retirement=float(values["incident.p_given_retirement.RED"]),
        rate_sc=float(values["incident.rate_per_race.SC"]),
        rate_vsc=float(values["incident.rate_per_race.VSC"]),
        rate_red=float(values["incident.rate_per_race.RED"]),
        sc_laps=laps("incident.sc_laps"),
        vsc_laps=laps("incident.vsc_laps"),
        sc_ratio=float(values["incident.sc_ratio"]),
        vsc_ratio=float(values["incident.vsc_ratio"]),
        sc_catchup_ratio=float(values["incident.sc_catchup_ratio"]),
        sc_queue_gap_s=float(values["incident.sc_queue_gap_s"]),
        restart_gap_s=float(values["incident.restart_gap_s"]),
        pit_bypass_s=float(values["incident.pit_bypass_s"]),
    )
