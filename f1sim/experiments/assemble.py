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

Strategy, Stage 5c (D-053), each optional:
- **Plan menu.** With `strategy.menu` (encoded plans, `estimation.strategy.encode`) and
  `strategy.menu_weight` (their probabilities), every car draws its plan from the menu on its own
  RIVAL_POLICY stream. The template's strategy then only sets the starting tyre age.
- **Policy.** With `policy.min_stint_laps`, the engine runs the contingency rules of `models.race.PolicyConfig`:
  - `policy.sc_min_stint_laps`, `policy.vsc_window_laps`;
  - `policy.late_laps_left`, `policy.late_min_age`, `policy.late_compound` (a role, for example SOFT);
  - `policy.red_flag_change`, `policy.team_orders` (`none` or `hold_position`).

Strategies, Stage 6a (D-056), each optional and per car (`<car_id>` is `<team_id>:<driver_id>`):
- `policy.car.<car_id>.*`, with the same fields as `policy.*`: the car's own contingency rules, in place of
  the race's (present when `policy.car.<car_id>.min_stint_laps` is).
- `strategy.energy_modes.<car_id>`: the car's energy mode per stint (-1 save, 0 neutral, 1 attack).
- `strategy.fixed.<car_id>`: the car keeps the template's plan even when the others draw from a plan menu.

Weather, Stage 5d (D-055): when `weather.rain_prob` is present, the engine models rain, wetness and the tyre
families (`models.race.WeatherConfig`). The template must then have INTERMEDIATE and WET compounds; the
other compounds are slicks. Parameters: `weather.rain_prob` (one value, or one per lap),
`weather.persistence`, `weather.wet_rates`, `weather.dry_rate`, `weather.start_wetness`,
`weather.penalty_base_s.<FAMILY>` and `weather.penalty_slope_s.<FAMILY>` for SLICK, INTERMEDIATE and WET,
`weather.switch_margin_s`, `weather.switch_margin_sd_s`, `weather.lgc_wetness`, `weather.hazard_factor`, and
optionally `weather.forced_rain` ((first lap, laps), ...).
"""
from __future__ import annotations

import numpy as np

from f1sim.errors import ConfigError
from f1sim.models.params import EngineValues
from f1sim.models.tyre_curves import curve_value
from f1sim.models.race import (
    FAMILY_NAMES, INTERMEDIATE, SLICK, WET, CarPlan, CarsConfig, EnergyConfig, FuelConfig, IncidentConfig, PaceConfig,
    PitConfig, PolicyConfig, RaceConfig, RulesConfig, TrafficConfig, TyreConfig, WeatherConfig,
)
from f1sim.models.seeding import Purpose, generator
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
    if "strategy.menu" in values:
        drawn = sampled_plans(template, values, comp_index, master_seed, simulation_index)
        # a car on a strategy you set (`strategy.fixed.<car_id>`, Stage 6a) keeps it; the others draw
        plans = [own if f"strategy.fixed.{e.car_id}" in values and bool(values[f"strategy.fixed.{e.car_id}"]) else d
                 for e, own, d in zip(entries, plans, drawn)]
    plans = with_energy_modes(template, values, plans)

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
    policy = policy_config(values, comp_index) if "policy.min_stint_laps" in values else None
    own_policies = car_policies(template, values, comp_index)
    weather = weather_config(template, values) if "weather.rain_prob" in values else None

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
        policy=policy,
        weather=weather,
        car_policies=own_policies,
    )


def sampled_plans(template: RaceTemplate, values: EngineValues, comp_index: dict[str, int], master_seed: int,
                  simulation_index: int) -> list[CarPlan]:
    """Each car's plan for this simulation, drawn from the menu on its own RIVAL_POLICY stream (D-053)."""
    from f1sim.estimation.strategy import decode

    menu = values["strategy.menu"]
    menu = menu if isinstance(menu, tuple) else (menu,)
    raw = values["strategy.menu_weight"]
    weights = np.asarray(raw if isinstance(raw, tuple) else (raw,), dtype=float)
    if len(weights) != len(menu) or np.any(weights < 0) or weights.sum() <= 0:
        raise ConfigError("strategy.menu_weight must give one weight of at least 0 per plan in strategy.menu")
    cum = np.cumsum(weights / weights.sum())
    out = []
    for car, spec in enumerate(template.strategies):
        u = generator(master_seed, simulation_index, Purpose.RIVAL_POLICY, car).random()
        plan = decode(str(menu[min(int(np.searchsorted(cum, u, side="right")), len(menu) - 1)]))
        stops = tuple((end, comp_index[plan[i + 1][0]]) for i, (_, end) in enumerate(plan[:-1]))
        out.append(CarPlan(comp_index[plan[0][0]], spec.start_tyre_age_laps, stops))
    return out


def policy_config(values: EngineValues, comp_index: dict[str, int], prefix: str = "policy.") -> PolicyConfig:
    """The policy from `<prefix>*` parameters: `policy.` for the race, `policy.car.<car_id>.` for one car."""
    def whole(name: str, default: int | None) -> int | None:
        return int(values[prefix + name]) if prefix + name in values else default

    late = str(values[prefix + "late_compound"]) if prefix + "late_compound" in values else ""
    if late and late not in comp_index:
        raise ConfigError(f"{prefix}late_compound {late!r} is not one of {', '.join(comp_index)}")
    orders = str(values[prefix + "team_orders"]) if prefix + "team_orders" in values else "none"
    if orders not in ("none", "hold_position"):
        raise ConfigError(f"{prefix}team_orders must be none or hold_position, got {orders!r}")
    return PolicyConfig(
        sc_min_stint_laps=whole("sc_min_stint_laps", None),
        vsc_window_laps=whole("vsc_window_laps", None),
        late_laps_left=whole("late_laps_left", 0),
        late_min_age=whole("late_min_age", 0),
        late_compound=comp_index[late] if late else -1,
        red_flag_change=bool(values[prefix + "red_flag_change"]) if prefix + "red_flag_change" in values else False,
        min_stint_laps=int(values[prefix + "min_stint_laps"]),
        hold_position=orders == "hold_position",
    )


def car_policies(template: RaceTemplate, values: EngineValues, comp_index: dict[str, int]
                 ) -> tuple[PolicyConfig | None, ...] | None:
    """Each car's own policy (Stage 6a): from `policy.car.<car_id>.*` when `policy.car.<car_id>.min_stint_laps`
    is present. None when no car has one."""
    out = tuple(policy_config(values, comp_index, f"policy.car.{e.car_id}.")
                if f"policy.car.{e.car_id}.min_stint_laps" in values else None for e in template.entries)
    return out if any(p is not None for p in out) else None


def with_energy_modes(template: RaceTemplate, values: EngineValues, plans: list[CarPlan]) -> list[CarPlan]:
    """`strategy.energy_modes.<car_id>`: the car's energy mode per stint (-1 save, 0 neutral, 1 attack)."""
    out = []
    for e, plan in zip(template.entries, plans):
        name = f"strategy.energy_modes.{e.car_id}"
        if name in values:
            raw = values[name]
            modes = tuple(int(m) for m in (raw if isinstance(raw, tuple) else (raw,)))
            plan = CarPlan(plan.start_compound, plan.start_tyre_age_laps, plan.stops, modes)
        out.append(plan)
    return out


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


def compound_family(name: str, is_dry: bool) -> int:
    if is_dry:
        return SLICK
    if name == "INTERMEDIATE":
        return INTERMEDIATE
    if name == "WET":
        return WET
    raise ConfigError(f"compound {name!r} is not dry, and is neither INTERMEDIATE nor WET")


def weather_config(template: RaceTemplate, values: EngineValues) -> WeatherConfig:
    comps = template.compounds
    family = tuple(compound_family(c, d) for c, d in zip(comps, template.compound_is_dry))
    missing = [n for n in ("INTERMEDIATE", "WET") if n not in comps]
    if missing:
        raise ConfigError(f"weather needs the compounds {', '.join(missing)} in the race template")
    rain = _floats(values["weather.rain_prob"])
    if len(rain) == 1:
        rain = rain * template.n_laps
    forced = values["weather.forced_rain"] if "weather.forced_rain" in values else ()
    if forced and not isinstance(forced[0], tuple):
        forced = (forced,)
    return WeatherConfig(
        rain_prob=rain,
        persistence=float(values["weather.persistence"]),
        wet_rates=_floats(values["weather.wet_rates"]),
        dry_rate=float(values["weather.dry_rate"]),
        start_wetness=_floats(values["weather.start_wetness"]),
        family=family,
        family_compound=(-1, comps.index("INTERMEDIATE"), comps.index("WET")),
        penalty_base_s=tuple(float(values[f"weather.penalty_base_s.{f}"]) for f in FAMILY_NAMES),
        penalty_slope_s=tuple(float(values[f"weather.penalty_slope_s.{f}"]) for f in FAMILY_NAMES),
        switch_margin_s=float(values["weather.switch_margin_s"]),
        switch_margin_sd_s=float(values["weather.switch_margin_sd_s"]),
        lgc_wetness=float(values["weather.lgc_wetness"]),
        hazard_factor=float(values["weather.hazard_factor"]) if "weather.hazard_factor" in values else 1.0,
        forced_rain=tuple((int(a), int(b)) for a, b in forced),
    )
