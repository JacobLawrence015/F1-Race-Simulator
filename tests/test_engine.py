"""Engine behaviour (brief section 16; TESTING.md section 4). Every race here is synthetic test input."""
from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from f1sim.engine.integrity import check_integrity
from f1sim.engine.race import _contaminated, _run_laps, draw_random_inputs, simulate_race
from f1sim.errors import ConfigError, IntegrityError
from f1sim.engine.integrity import raise_on_failure
from f1sim.models.race import ATTRIBUTION_COMPONENTS, CarPlan, TyreConfig, result_hash
from tests.conftest import make_config, run_checked


def test_same_config_same_result_and_seed_matters():
    cfg = make_config(n=8, laps=25)
    assert result_hash(simulate_race(cfg)) == result_hash(simulate_race(cfg))
    assert result_hash(simulate_race(make_config(n=8, laps=25, seed=2))) != result_hash(simulate_race(cfg))
    assert result_hash(simulate_race(make_config(n=8, laps=25, sim=1))) != result_hash(simulate_race(cfg))


def test_tyre_age_rises_by_one_and_resets_at_each_stop():
    plans = [CarPlan(0, 3, ((6, 1), (14, 2)))]
    res = run_checked(make_config(n=1, laps=20, plans=plans, noise_sd=0.0))
    age = res.laps.tyre_age_laps[0]
    comp = res.laps.compound[0]
    assert age.tolist() == [3, 4, 5, 6, 7, 8] + list(range(0, 8)) + list(range(0, 6))
    assert comp.tolist() == [0] * 6 + [1] * 8 + [2] * 6
    assert np.flatnonzero(res.laps.pit_in[0]).tolist() == [5, 13]
    assert np.flatnonzero(res.laps.pit_out[0]).tolist() == [6, 14]


@pytest.mark.parametrize("noise", [0.0, 0.4])
def test_pit_stop_changes_race_time_by_the_expected_amount(noise):
    """One car, clean air: a stop on lap 10 onto a new set of the same compound costs exactly
    lane loss + stationary time - the degradation saved on the fresher tyre (same seed, same noise)."""
    laps, stop, deg = 30, 10, 0.05
    kw = dict(n=1, laps=laps, noise_sd=noise, deg=(0.08, deg, 0.03), dry_specs=0, lane_loss=21.0, stationary=2.4)
    no_stop = run_checked(make_config(plans=[CarPlan(1, 0)], **kw))
    one_stop = run_checked(make_config(plans=[CarPlan(1, 0, ((stop, 1),))], **kw))
    saved = deg * stop * (laps - stop)  # after the stop each remaining lap runs on a set `stop` laps younger
    expected = 21.0 + 2.4 - saved
    diff = one_stop.classification.total_time_s[0] - no_stop.classification.total_time_s[0]
    assert diff == pytest.approx(expected, abs=1e-9)


def test_pit_stop_onto_a_different_compound_matches_the_lap_model():
    laps, stop = 24, 9
    kw = dict(n=1, laps=laps, noise_sd=0.3, dry_specs=0, deg=(0.08, 0.05, 0.03), compound_offset=(0.0, 0.4, 0.8))
    a = run_checked(make_config(plans=[CarPlan(1, 0)], **kw))
    b = run_checked(make_config(plans=[CarPlan(1, 0, ((stop, 2),))], **kw))
    tyre_a = sum(0.4 + 0.05 * (l - 1) for l in range(stop + 1, laps + 1))
    tyre_b = sum(0.8 + 0.03 * (l - stop - 1) for l in range(stop + 1, laps + 1))
    expected = 21.0 + 2.5 + tyre_b - tyre_a
    assert b.classification.total_time_s[0] - a.classification.total_time_s[0] == pytest.approx(expected, abs=1e-9)


def test_components_sum_exactly_to_each_lap_time():
    res = run_checked(make_config(n=10, laps=30))
    total = sum(res.attribution[c] for c in ATTRIBUTION_COMPONENTS)
    mask = res.laps.completed
    assert np.max(np.abs(total[mask] - res.laps.lap_time_s[mask])) < 1e-9
    assert np.all(res.attribution["traffic"][mask] >= -1e-12)


def test_fuel_falls_every_lap_and_never_goes_negative():
    res = run_checked(make_config(n=4, laps=40, fuel_start=61.0, burn=1.5))
    fuel = res.laps.fuel_kg
    assert np.all(np.diff(fuel, axis=1)[res.laps.completed[:, 1:]] < 0)
    assert np.nanmin(fuel) >= 0


def test_a_faster_car_never_passes_automatically():
    # Car 1 starts behind and is 1 s a lap faster, but the pass probability ceiling is 0: it stays behind.
    kw = dict(n=2, laps=20, car_offset=[1.0, 0.0], noise_sd=0.0, plans=[CarPlan(0, 0)] * 2, dry_specs=0)
    held = run_checked(make_config(p_max=0.0, **kw))
    assert held.classification.position.tolist() == [1.0, 2.0]
    assert held.attribution["traffic"][1, 1:].min() > 0.9  # held behind on every lap after lap 1
    assert not any(e.kind == "OVERTAKE" for e in held.events)
    passed = run_checked(make_config(p_max=1.0, steepness=50.0, **kw))
    assert passed.classification.position.tolist() == [2.0, 1.0]
    assert sum(e.kind == "OVERTAKE" for e in passed.events) == 1


def test_pass_rate_follows_the_logistic_curve():
    # Advantage exactly at the threshold: the per-attempt chance is p_max / 2 = 0.25.
    passes = 0
    trials = 400
    for seed in range(trials):
        cfg = make_config(n=2, laps=2, car_offset=[0.3, 0.0], noise_sd=0.0, plans=[CarPlan(0, 0)] * 2,
                          dry_specs=0, seed=seed, threshold=0.3, p_max=0.5, slot_gap=0.0)
        res = simulate_race(cfg)
        passes += any(e.kind == "OVERTAKE" and e.lap == 1 for e in res.events)
    assert abs(passes / trials - 0.25) < 0.07  # about 3.2 standard errors


def test_lapped_and_unclassified_cars():
    offsets = [0.0, 0.2, 4.0, 25.0]  # car 2 loses a lap; car 3 loses so many it is not classified
    res = run_checked(make_config(n=4, laps=30, car_offset=offsets, noise_sd=0.0))
    c = res.classification
    assert c.laps_completed.tolist()[:2] == [30, 30]
    assert c.laps_completed[2] == 29 and c.finish_status[2] == "LAPPED" and c.position[2] == 3
    assert c.laps_completed[3] < 27 and c.finish_status[3] == "NOT_CLASSIFIED" and np.isnan(c.position[3])
    assert c.points[3] == 0.0
    # Laps after a car took the flag are missing, not zero.
    assert np.isnan(res.laps.lap_time_s[2, 29]) and not res.laps.completed[2, 29]


def test_tyre_rule_breach_is_a_disqualification():
    plans = [CarPlan(1, 0, ((10, 2),)), CarPlan(1, 0), CarPlan(1, 0, ((12, 0),))]
    res = run_checked(make_config(n=3, laps=25, car_offset=[0.5, 0.0, 1.0], plans=plans))
    c = res.classification
    assert c.finish_status[1] == "DSQ" and np.isnan(c.position[1]) and c.points[1] == 0
    assert any(e.kind == "TYRE_RULE_BREACH" and e.car_index == 1 for e in res.events)
    assert sorted(c.position[[0, 2]].tolist()) == [1.0, 2.0]


def test_single_car_race():
    res = run_checked(make_config(n=1, laps=5, plans=[CarPlan(0, 0, ((2, 1),))]))
    assert res.classification.position.tolist() == [1.0] and res.classification.points.tolist() == [25.0]


def test_a_finished_car_never_disturbs_one_still_racing():
    """Z is just ahead of X when the leader takes the flag: Z still has a lap to run, X takes the flag.
    X is faster on the final lap. Without the rule it would pass Z after finishing; with it, Z runs free."""
    laps, gap = 20, 0.5
    deg_z, threshold = 0.1, 1.85   # X's advantage d*(l-1) first exceeds the threshold on lap 20
    plans = [CarPlan(0, 0)] * 3

    def config(lead_offset: float):
        cfg = make_config(n=3, laps=laps, car_offset=[lead_offset, 4.0, 4.0], noise_sd=0.0, plans=plans,
                          dry_specs=0, p_max=1.0, steepness=1000.0, threshold=threshold, min_gap=gap,
                          fuel_start=40.0, burn=1.0, slot_gap=0.25)
        deg = np.array([[0.0, 0.0, 0.0], [deg_z, deg_z, deg_z], [0.0, 0.0, 0.0]])
        return replace(cfg, tyres=TyreConfig(cfg.tyres.compounds, cfg.tyres.is_dry, cfg.tyres.offset_s, deg))

    probe = simulate_race(config(0.0))
    z_lap19 = probe.laps.cumulative_time_s[1, laps - 2]
    leader_finish = probe.laps.cumulative_time_s[0, laps - 1]
    # Choose the leader's pace so it finishes between Z's and X's crossings of lap 19.
    offset = (z_lap19 + gap / 2 - leader_finish) / laps
    cfg = config(offset)
    first = _run_laps(cfg, draw_random_inputs(cfg), flag_time=None)
    assert _contaminated(first), "the scenario must trigger the rule"
    res = simulate_race(cfg)
    raise_on_failure(res)
    c = res.classification
    assert c.laps_completed.tolist() == [laps, laps, laps - 1]
    assert res.attribution["traffic"][1, laps - 1] == 0.0
    assert not any(e.kind == "OVERTAKE" and e.lap == laps for e in res.events)


def test_integrity_holds_over_many_random_races():
    rng = np.random.default_rng(99)
    for k in range(300):
        n = int(rng.integers(1, 13))
        laps = int(rng.integers(3, 45))
        plans = []
        for _ in range(n):
            n_stops = int(rng.integers(0, min(3, laps - 1) + 1))
            stop_laps = sorted(rng.choice(np.arange(1, laps), size=n_stops, replace=False).tolist()) if n_stops else []
            plans.append(CarPlan(int(rng.integers(0, 3)), int(rng.integers(0, 6)),
                                 tuple((int(l), int(rng.integers(0, 3))) for l in stop_laps)))
        cfg = make_config(
            n=n, laps=laps, seed=k, car_offset=rng.uniform(0, 3, n), driver_offset=rng.normal(0, 0.3, n),
            noise_sd=list(rng.uniform(0, 1.0, n)), grid=rng.permutation(np.arange(1, n + 1)), plans=plans,
            min_gap=float(rng.uniform(0, 1.5)), p_max=float(rng.uniform(0, 1)), steepness=float(rng.uniform(0, 20)),
            threshold=float(rng.uniform(-0.5, 1.5)), slot_gap=float(rng.uniform(0, 0.5)),
            lane_loss=float(rng.uniform(15, 30)), fuel_start=float(laps * 2.0), burn=2.0,
        )
        run_checked(cfg)


@pytest.mark.parametrize("tamper, check", [
    ("swap_positions", "2_order_consistent"),
    ("bad_lap_time", "5_cumulative_time"),
    ("tyre_age", "7_tyre_age"),
    ("fuel_up", "8_fuel_energy"),
    ("points", "10_points_sum"),
])
def test_integrity_checks_catch_planted_defects(tamper, check):
    cfg = make_config(n=6, laps=20)
    res = simulate_race(cfg)
    c, lt = res.classification, res.laps
    if tamper == "swap_positions":
        pos = c.position.copy()
        a, b = int(np.argmin(pos)), int(np.argmax(pos))
        pos[a], pos[b] = pos[b], pos[a]
        res = replace(res, classification=replace(c, position=pos))
    elif tamper == "bad_lap_time":
        t = lt.lap_time_s.copy()
        t[0, 5] += 1.0
        res = replace(res, laps=replace(lt, lap_time_s=t))
    elif tamper == "tyre_age":
        age = lt.tyre_age_laps.copy()
        age[0, 3] = 0
        res = replace(res, laps=replace(lt, tyre_age_laps=age))
    elif tamper == "fuel_up":
        fuel = lt.fuel_kg.copy()
        fuel[0, 4] = fuel[0, 3] + 1
        res = replace(res, laps=replace(lt, fuel_kg=fuel))
    elif tamper == "points":
        pts = c.points.copy()
        pts[0] += 1
        res = replace(res, classification=replace(c, points=pts))
    outcomes = {o.check: o.status for o in check_integrity(cfg, res)}
    assert outcomes[check] == "failed"
    with pytest.raises(IntegrityError):
        raise_on_failure(replace(res, integrity=check_integrity(cfg, res)))


@pytest.mark.parametrize("change, message", [
    (dict(fuel_start=10.0, burn=1.5), "fuel would run out"),
    (dict(plans=[CarPlan(0, 0, ((30, 1),))] * 3), "not allowed"),
    (dict(grid=[1, 1, 2]), "grid_position"),
    (dict(car_offset=[0.0, float("nan"), 0.0]), "non-finite"),
    (dict(p_max=1.5), "maximum"),
])
def test_malformed_configs_are_refused(change, message):
    with pytest.raises(ConfigError, match=message):
        make_config(n=3, laps=30, **change)
