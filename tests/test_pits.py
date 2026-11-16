"""Stage 5b: stationary-time distribution, double stacks, lane loss, pass counting and the overtaking scale
(D-052). Every number here is invented test input."""
from __future__ import annotations

import dataclasses

import numpy as np
import pandas as pd
import pytest

from f1sim.engine.integrity import raise_on_failure
from f1sim.engine.race import draw_random_inputs, simulate_race
from f1sim.errors import ConfigError
from f1sim.estimation.overtaking import SCALES, PassFacts, count_swaps, fit_scale, simulated_passes
from f1sim.estimation.pits import StopFacts, estimate_pits
from f1sim.estimation.v3 import load_v3_config
from f1sim.models.race import CarPlan, IncidentConfig, PitConfig
from tests.conftest import make_config


def with_pit(cfg, **kw):
    return dataclasses.replace(cfg, pit=PitConfig(cfg.pit.lane_loss_s, cfg.pit.stationary_s, **kw))


def test_default_pit_config_is_the_fixed_stationary_time():
    cfg = make_config(n=6, laps=20, seed=3)
    a, b = simulate_race(cfg), simulate_race(with_pit(cfg))
    assert np.array_equal(a.laps.lap_time_s, b.laps.lap_time_s, equal_nan=True)
    assert draw_random_inputs(cfg).pit_z is None


def test_stationary_spread_and_delay():
    n, laps = 6, 20
    cfg = make_config(n=n, laps=laps, seed=3, stationary=2.5, car_offset=[3.0 * i for i in range(n)])
    res = simulate_race(with_pit(cfg, stationary_log_sd=0.2))
    raise_on_failure(res)
    rnd = draw_random_inputs(with_pit(cfg, stationary_log_sd=0.2))
    stop = laps // 2 - 1                                   # make_config stops every car on lap laps // 2
    assert res.attribution["pit_stationary"][:, stop] == pytest.approx(2.5 * np.exp(0.2 * rnd.pit_z[:, stop]))
    delayed = simulate_race(with_pit(cfg, delay_prob=1.0, delay_s=(7.0,)))
    assert delayed.attribution["pit_stationary"][:, stop] == pytest.approx([2.5 + 7.0] * n)
    with pytest.raises(ConfigError, match="lists no delays"):
        PitConfig(20.0, [2.5], delay_prob=0.1)


def test_double_stack_queue():
    n, laps = 4, 20
    # cars 0 and 1 are teammates and cross the line 0.6 s apart; cars 2 and 3 are far behind
    cfg = make_config(n=n, laps=laps, seed=1, car_offset=[0.0, 0.0, 5.0, 5.0], noise_sd=0.0, stationary=2.5,
                      plans=[CarPlan(1, 0, ((10, 2),)) for _ in range(n)], slot_gap=0.6, min_gap=0.6, p_max=0.0)
    cfg = dataclasses.replace(cfg, cars=dataclasses.replace(cfg.cars, team_index=np.array([0, 0, 1, 2])))
    plain = simulate_race(cfg)
    queued = simulate_race(with_pit(cfg, queue_buffer_s=1.0))
    raise_on_failure(queued)
    start = plain.laps.cumulative_time_s[:, 8]
    gap = start[1] - start[0]
    assert gap == pytest.approx(0.6)
    stat = queued.attribution["pit_stationary"][:, 9]
    assert stat[0] == pytest.approx(2.5)
    assert stat[1] == pytest.approx(2.5 + max(0.0, 2.5 + 1.0 - gap))      # waits for the first car plus the buffer
    assert stat[2] == pytest.approx(2.5) and stat[3] == pytest.approx(2.5)   # different teams never queue
    assert plain.attribution["pit_stationary"][1, 9] == pytest.approx(2.5)


def test_double_stack_under_a_safety_car_costs_the_second_car():
    n, laps = 4, 20
    cfg = make_config(n=n, laps=laps, seed=1, car_offset=[0.0, 0.3, 0.6, 0.9],
                      plans=[CarPlan(1, 0, ((11, 2),)) for _ in range(n)])
    cfg = dataclasses.replace(cfg, cars=dataclasses.replace(cfg.cars, team_index=np.array([0, 0, 1, 1])),
                              incidents=IncidentConfig([0.0] * n, [0.0] * n, [0.0] * n, 0, 0, 0, 0, 0, 0, (4,), (2,),
                                                       1.4, 1.35, 1.2, 1.0, 0.25, 25.0, (("SC", 9, 4),)))
    res = simulate_race(with_pit(cfg, queue_buffer_s=1.0))
    raise_on_failure(res)
    stat = res.attribution["pit_stationary"][:, 10]
    assert stat[1] > stat[0] and stat[3] > stat[2]          # one gap apart in the queue, so the second car waits


def test_count_swaps():
    pos = np.array([[1, 1, 2, 2], [2, 2, 1, 1], [3, 3, 3, 3]], dtype=float)
    pit = np.zeros((3, 4), dtype=bool)
    assert count_swaps(pos, pit, set()) == 1                 # lap 3: car 1 passes car 0
    assert count_swaps(pos, pit, {3}) == 0                   # that lap is neutralised
    pit2 = pit.copy()
    pit2[0, 1] = True                                        # car 0 pits at the end of lap 2
    assert count_swaps(pos, pit2, set()) == 0
    three = np.array([[1, 3], [2, 1], [3, 2]], dtype=float)  # car 2 and car 1 both pass car 0
    assert count_swaps(three, np.zeros((3, 2), bool), set()) == 2


def test_simulated_passes_match_overtake_events():
    cfg = make_config(n=10, laps=30, seed=4, car_offset=[0.3 * (9 - i) for i in range(10)], p_max=0.5,
                      plans=[CarPlan(1, 0, ()) for _ in range(10)], dry_specs=1)
    for sim in range(5):
        res = simulate_race(dataclasses.replace(cfg, simulation_index=sim))
        events = sum(1 for e in res.events if e.kind == "OVERTAKE" and e.lap >= 2)
        assert simulated_passes(res) == events > 0


def test_fit_scale_recovers_a_planted_scale():
    facts = [PassFacts(f"e{i}", 40, {s: 20.0 * s for s in SCALES}) for i in range(10)]
    scale, ratio = fit_scale(facts, prior_weight=0.1)
    assert scale == pytest.approx(2.0, rel=0.05) and ratio == pytest.approx(0.5)
    assert fit_scale([], 2.0)[0] == 1.0
    weak = fit_scale(facts[:1], prior_weight=50.0)[0]
    assert 1.0 < weak < scale                                # a strong prior holds it near 1


def test_estimate_pits():
    cfg = load_v3_config()
    rng = np.random.default_rng(0)
    rows = []
    for _ in range(200):
        team = rng.choice(["a", "b"])
        stat = (2.4 if team == "a" else 3.2) * np.exp(0.1 * rng.standard_normal())
        if rng.random() < 0.2:
            stat += 6.0
        rows.append({"team_id": team, "stationary_s": stat, "lane_s": 22.0, "lane_loss_s": 19.0})
    hist = [StopFacts(f"e{i}", pd.DataFrame(rows[i::5])) for i in range(5)]
    est = estimate_pits(hist, ["a", "b", "c"], cfg, lane_time=25.0, lane_stops=100, fallback_lane_loss=20.0)
    assert est.stationary_by_team["a"][0] == pytest.approx(2.4, abs=0.1)
    assert est.stationary_by_team["b"][0] == pytest.approx(3.2, abs=0.15)
    assert 2.4 < est.stationary_by_team["c"][0] < 3.2 and est.stationary_by_team["c"][1] == 0   # no stops: the field
    assert est.log_sd == pytest.approx(0.1, abs=0.03)
    assert est.delay_prob == pytest.approx(0.2, abs=0.06)
    assert np.median(est.delays_s) == pytest.approx(6.0, abs=0.5)
    b0, bw = cfg.p("bypass_offset_s")
    assert est.lane_loss_s == pytest.approx(25.0 - (3.0 * 5 + b0 * bw) / (5 + bw))
    none = estimate_pits([], ["a"], cfg, lane_time=None, lane_stops=0, fallback_lane_loss=20.0)
    assert none.lane_loss_s == 20.0 and none.delays_s == cfg.default_delays


def test_map_simulations_is_the_same_for_any_worker_count(demo):
    from f1sim.experiments.runner import RunSpec, map_simulations

    spec = RunSpec(demo.template, demo.layers.resolve(), 11, 6)
    one = map_simulations([spec, spec], simulated_passes, workers=1)
    two = map_simulations([spec, spec], simulated_passes, workers=2)
    assert one == two and one[0] == one[1] and len(one[0]) == 6


def test_assembled_pit_config(demo):
    from f1sim.config.layers import LayeredParameters
    from f1sim.experiments.assemble import build_race_config
    from f1sim.models.params import Layer, Origin, Param, Status

    extra = tuple(Param(name, value, "s", Status.ASSUMED, Origin.DEFAULT, Layer.DEFAULT, "test")
                  for name, value in (("pit.stationary_log_sd", 0.15), ("pit.delay_prob", 0.1), ("pit.delay_s", (2.0, 8.0)),
                                      ("pit.queue_buffer_s", 1.0)))
    layers = LayeredParameters(demo.layers.defaults + extra, demo.layers.estimated, demo.layers.overrides)
    cfg = build_race_config(demo.template, layers.resolve().to_engine_values(None), 1, 0)
    assert cfg.pit.stationary_log_sd == 0.15 and cfg.pit.delay_s == (2.0, 8.0) and cfg.pit.queue_buffer_s == 1.0
    raise_on_failure(simulate_race(cfg))
    plain = build_race_config(demo.template, demo.layers.resolve().to_engine_values(None), 1, 0)
    assert plain.pit.queue_buffer_s is None and not plain.pit.random
