"""Stage 5c: strategy policies in the engine (D-053). Every number here is invented test input."""
from __future__ import annotations

import dataclasses

import numpy as np
import pytest

from f1sim.engine.integrity import check_integrity, raise_on_failure
from f1sim.engine.race import simulate_race
from f1sim.errors import ConfigError
from f1sim.models.race import CarPlan, IncidentConfig, PolicyConfig
from tests.conftest import make_config


def incidents(n, forced=(), hazard=0.0, p_sc=0.0, rates=(0.0, 0.0, 0.0)):
    return IncidentConfig([hazard] * n, [0.0] * n, [0.0] * n, p_sc, 0.0, 0.0, *rates, (3, 5), (2,), 1.4, 1.35, 1.2,
                          1.0, 0.25, 25.0, tuple(forced))


def setup(n, laps, plans, forced=(), policy=None, **kw):
    cfg = make_config(n=n, laps=laps, seed=2, plans=plans, **kw)
    return dataclasses.replace(cfg, incidents=incidents(n, forced), policy=policy)


def stop_laps(res, car):
    return [e.lap for e in res.events if e.kind == "PIT_STOP" and e.car_index == car]


def test_an_empty_policy_follows_the_plans_exactly():
    plans = [CarPlan(1, 0, ((12, 2),)) for _ in range(6)]
    a = simulate_race(setup(6, 25, plans, forced=[("SC", 8, 3)]))
    b = simulate_race(setup(6, 25, plans, forced=[("SC", 8, 3)], policy=PolicyConfig()))
    raise_on_failure(b)
    assert np.array_equal(a.laps.lap_time_s, b.laps.lap_time_s, equal_nan=True)
    assert [stop_laps(a, i) for i in range(6)] == [[12]] * 6


def test_safety_car_brings_the_stop_forward_and_later_stops_move():
    plans = [CarPlan(1, 0, ((20, 2), (24, 0))), CarPlan(1, 0, ((5, 2), (24, 0)))]
    pol = PolicyConfig(sc_min_stint_laps=8, min_stint_laps=6)
    res = simulate_race(setup(2, 30, plans, forced=[("SC", 10, 3)], policy=pol))
    raise_on_failure(res)
    assert stop_laps(res, 0) == [10, 24]          # 10-lap stint: pits under the SC; 24 is still 14 laps on
    assert stop_laps(res, 1) == [5, 24]           # stopped on lap 5: its stint is under 8 laps through the SC


def test_early_stop_pushes_a_later_stop_to_keep_the_minimum_stint():
    plans = [CarPlan(1, 0, ((20, 2), (22, 0)))]
    pol = PolicyConfig(sc_min_stint_laps=8, min_stint_laps=6)
    res = simulate_race(setup(1, 30, plans, forced=[("SC", 18, 2)], policy=pol))
    raise_on_failure(res)
    assert stop_laps(res, 0) == [18, 24]          # 22 is only 4 laps after 18: moved to 18 + 6


def test_vsc_window():
    plans = [CarPlan(1, 0, ((14, 2),)), CarPlan(1, 0, ((20, 2),))]
    res = simulate_race(setup(2, 30, plans, forced=[("VSC", 10, 2)], policy=PolicyConfig(vsc_window_laps=5)))
    raise_on_failure(res)
    assert stop_laps(res, 0) == [10] and stop_laps(res, 1) == [20]


def test_late_free_stop_under_a_safety_car():
    plans = [CarPlan(1, 0, ((10, 2),)), CarPlan(1, 0, ((22, 2),))]
    pol = PolicyConfig(sc_min_stint_laps=8, late_laps_left=10, late_min_age=8, late_compound=0)
    res = simulate_race(setup(2, 30, plans, forced=[("SC", 24, 3)], policy=pol))
    raise_on_failure(res)
    assert stop_laps(res, 0) == [10, 24]          # no stop left, 14-lap-old tyres, 6 laps to go: fresh softs
    assert res.laps.compound[0, 24] == 0
    assert stop_laps(res, 1) == [22]              # its tyres are 2 laps old
    assert not any(e.kind == "TYRE_RULE_BREACH" for e in res.events)


def test_red_flag_tyre_change():
    plans = [CarPlan(1, 0, ((20, 2),)), CarPlan(1, 0, ((5, 2),))]
    res = simulate_race(setup(2, 30, plans, forced=[("RED", 12, 1)], policy=PolicyConfig(red_flag_change=True)))
    raise_on_failure(res)
    changes = [(e.car_index, e.lap) for e in res.events if e.kind == "TYRE_CHANGE"]
    assert changes == [(0, 12), (1, 12)]
    assert res.laps.compound[0, 12] == 2 and res.laps.tyre_age_laps[0, 12] == 0
    assert stop_laps(res, 0) == []                # the change used up its planned stop
    assert res.laps.compound[1, 12] == 2 and res.laps.tyre_age_laps[1, 12] == 0   # a fresh set of the same
    assert res.attribution["pit_lane"][:, 11].sum() == 0
    off = simulate_race(setup(2, 30, plans, forced=[("RED", 12, 1)], policy=PolicyConfig()))
    assert stop_laps(off, 0) == [20] and not any(e.kind == "TYRE_CHANGE" for e in off.events)


def test_hold_position_team_orders():
    n = 2
    plans = [CarPlan(1, 0, ((15, 2),)) for _ in range(n)]
    base = make_config(n=n, laps=30, seed=3, plans=plans, car_offset=[0.0, -1.5], p_max=0.9, threshold=0.2)
    base = dataclasses.replace(base, cars=dataclasses.replace(base.cars, team_index=np.array([0, 0])))
    free = simulate_race(base)
    held = simulate_race(dataclasses.replace(base, policy=PolicyConfig(hold_position=True)))
    raise_on_failure(held)
    assert any(e.kind == "OVERTAKE" for e in free.events)
    assert not any(e.kind == "OVERTAKE" for e in held.events)
    assert held.laps.position[0, 13] == 1         # still ahead before the stops (a pit stop can still swap them)


def test_policies_pass_integrity_in_random_races():
    rng = np.random.default_rng(3)
    for sim in range(150):
        n, laps = 8, 30
        plans = []
        for _ in range(n):
            if rng.random() < 0.5:
                plans.append(CarPlan(int(rng.integers(0, 3)), 0, ((int(rng.integers(8, 22)), int(rng.integers(0, 3))),)))
            else:
                a = int(rng.integers(6, 13))
                plans.append(CarPlan(0, 0, ((a, 1), (a + int(rng.integers(6, 12)), 2))))
        plans = [p if len({p.start_compound, *[c for _, c in p.stops]}) >= 2 else CarPlan(0, 0, ((12, 2),)) for p in plans]
        cfg = make_config(n=n, laps=laps, seed=sim % 11, sim=sim, plans=plans, car_offset=[0.3 * i for i in range(n)])
        cfg = dataclasses.replace(cfg, incidents=incidents(n, hazard=0.01, p_sc=0.5, rates=(0.6, 0.6, 0.3)),
                                  policy=PolicyConfig(sc_min_stint_laps=6, vsc_window_laps=4, late_laps_left=10,
                                                      late_min_age=6, late_compound=0, red_flag_change=True,
                                                      min_stint_laps=4))
        raise_on_failure(simulate_race(cfg))


def test_policy_validation_and_check_7():
    with pytest.raises(ConfigError):
        PolicyConfig(min_stint_laps=0)
    with pytest.raises(ConfigError, match="late_compound"):
        dataclasses.replace(make_config(n=2, laps=10), policy=PolicyConfig(late_compound=5))
    cfg = setup(2, 30, [CarPlan(1, 0, ((20, 2),))] * 2, policy=PolicyConfig(red_flag_change=True))
    res = simulate_race(cfg)
    age = res.laps.tyre_age_laps.copy()
    age[0, 8] = 0.0                                # a reset with no stop and no red flag
    tampered = dataclasses.replace(res, laps=dataclasses.replace(res.laps, tyre_age_laps=age))
    assert {o.check: o for o in check_integrity(cfg, tampered)}["7_tyre_age"].status == "failed"


# --- plan menus and assembly ------------------------------------------------------------------------

def _model(n_laps=40):
    from f1sim.estimation.strategy import enumerate_plans

    roles = ("HARD", "MEDIUM", "SOFT")
    offset = {"HARD": 0.0, "MEDIUM": -0.3, "SOFT": -0.6}
    curve = {r: d * np.arange(n_laps + 41, dtype=float) for r, d in zip(roles, (0.03, 0.05, 0.09))}
    return roles, offset, curve, enumerate_plans(n_laps, roles, offset, curve, 22.0, min_stint=6, max_stops=2)


def test_enumerated_plans_agree_with_the_v1_search():
    from f1sim.estimation.strategy import decode, encode
    from f1sim.estimation.v1 import best_plan

    roles, offset, curve, plans = _model()
    plan, cost = best_plan(40, roles, offset, curve, 22.0, min_stint=6, max_stops=2)
    assert plans[0][1] == plan and plans[0][0] == pytest.approx(cost)
    assert all(a[0] <= b[0] for a, b in zip(plans[:-1], plans[1:]))
    assert decode(encode(plans[5][1])) == plans[5][1] and encode((("MEDIUM", 24), ("HARD", None))) == "MEDIUM@24,HARD"


def test_menu_weights():
    from f1sim.estimation.strategy import build_menu, decode

    roles, offset, curve, plans = _model()
    texts, weights, base, alt = build_menu(plans, 40, 0.05, 0.25, min_stint=6, min_weight=1e-4)
    assert sum(weights) == pytest.approx(1.0, abs=1e-4) and decode(texts[0]) == base
    stops_of = {len(base): 0.0, len(alt): 0.0}
    for t, w in zip(texts, weights):
        p = decode(t)
        stops_of[len(p)] += w
        ends = [0] + [e for _, e in p[:-1]] + [40]
        assert all(b - a >= 6 for a, b in zip(ends[:-1], ends[1:]))
        assert all(abs(e - s) <= np.ceil(3 * 0.05 * 40) for (_, e), (_, s) in zip(p[:-1], (base if len(p) == len(base) else alt)[:-1]))
    assert stops_of[len(alt)] == pytest.approx(0.25, abs=0.01)


def test_estimate_variation_shrinks_toward_the_priors():
    from f1sim.estimation.strategy import StopFacts, estimate_variation

    assert estimate_variation([], (0.08, 20), (0.2, 20)) == (0.08, 0.2, 0, 0)
    facts = [StopFacts(f"e{i}", (-0.1, 0.0, 0.1, 0.05, -0.05) * 20, 20, 10) for i in range(5)]
    spread, other, n, cars = estimate_variation(facts, (0.08, 20), (0.2, 20))
    assert n == 500 and cars == 100
    assert 0.07 < spread < 0.08 + 0.1 and spread == pytest.approx(np.sqrt((500 * (1.4826 * 0.05) ** 2 + 20 * 0.08 ** 2) / 520))
    assert other == pytest.approx((50 + 4) / 120)


def test_assembled_menu_and_policy(demo):
    from f1sim.config.layers import LayeredParameters
    from f1sim.experiments.assemble import build_race_config
    from f1sim.models.params import Layer, Origin, Param, Status

    menu = ("MEDIUM@10,HARD", "MEDIUM@14,HARD", "SOFT@8,MEDIUM@20,HARD")
    extra = (("strategy.menu", menu), ("strategy.menu_weight", (0.5, 0.3, 0.2)), ("policy.min_stint_laps", 6),
             ("policy.sc_min_stint_laps", 8), ("policy.late_compound", "SOFT"), ("policy.late_laps_left", 10),
             ("policy.red_flag_change", True), ("policy.team_orders", "hold_position"))
    params = tuple(Param(n, v, "-", Status.ASSUMED, Origin.DEFAULT, Layer.DEFAULT, "test") for n, v in extra)
    layers = LayeredParameters(demo.layers.defaults + params, demo.layers.estimated, demo.layers.overrides)
    values = layers.resolve().to_engine_values(None)
    seen = set()
    for sim in range(30):
        cfg = build_race_config(demo.template, values, 9, sim)
        again = build_race_config(demo.template, values, 9, sim)
        assert [p.stops for p in cfg.plans] == [p.stops for p in again.plans]      # reproducible
        seen |= {p.stops for p in cfg.plans}
    assert len(seen) == 3                                   # every plan in the menu is drawn
    pol = cfg.policy
    assert pol.sc_min_stint_laps == 8 and pol.red_flag_change and pol.hold_position
    assert pol.late_compound == demo.template.compounds.index("SOFT") and pol.vsc_window_laps is None
    raise_on_failure(simulate_race(cfg))
