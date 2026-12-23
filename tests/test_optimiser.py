"""Stage 6b: the strategy optimiser (D-057). Invented test input, or the labelled synthetic demo."""
from __future__ import annotations

import dataclasses
from types import SimpleNamespace

import numpy as np
import pytest

from f1sim.config.layers import LayeredParameters
from f1sim.errors import ConfigError
from f1sim.experiments.assemble import build_race_config
from f1sim.models.params import Layer, Origin, Param, Status
from f1sim.strategy import optimiser as op
from f1sim.strategy.environment import REFERENCE, Environment, rival_rules
from f1sim.strategy.evaluate import FEATURES, F, Evaluation, evaluate
from f1sim.strategy.files import CarStrategy, Strategy, apply_to, load_strategy, to_yaml
from f1sim.strategy.pool import Plan, RacePool, candidate_of, plan_of
from f1sim.strategy.report import render_optimisation

SMALL = dict(coarse_step_laps=16, screen_simulations=4, search_simulations=8, refine_top=1, rules_top=1, joint_top=2,
             finalists=2, max_stops=1)


@pytest.fixture(scope="module")
def env(demo):
    """The demo race with race-wide contingency rules, as a strategy environment."""
    rules = {"min_stint_laps": 8, "sc_min_stint_laps": 8, "vsc_window_laps": 5, "red_flag_change": True}
    params = tuple(Param(f"policy.{k}", v, "-", Status.ASSUMED, Origin.DEFAULT, Layer.DEFAULT, "test") for k, v in rules.items())
    layers = LayeredParameters(demo.layers.defaults + params, demo.layers.estimated, demo.layers.overrides)
    r = rival_rules(layers)
    cars = tuple(CarStrategy(c, (("MEDIUM", 30), ("HARD", None)), contingency=dict(r)) for c in ("ferrari:leclerc", "ferrari:hamilton"))
    return Environment("lap_time", demo.template, layers, SimpleNamespace(fit=None), r, Strategy(REFERENCE, "", None, cars, "", ""), "test")


def test_every_legal_plan_on_the_grid():
    plans = op.enumerate_plans(40, ("HARD", "MEDIUM"), dry_specs=2, min_stint=8, max_stops=2, step=8)
    one = [p for p in plans if len(p) == 2]
    assert len(one) == 2 * 4 and (("HARD", 8), ("MEDIUM", None)) in one           # stops on laps 8, 16, 24, 32
    assert len(plans) - len(one) == 6 * 6                                         # six sequences, six pairs of laps
    assert all(len({c for c, _ in p}) == 2 for p in plans)
    only = op.enumerate_plans(40, ("HARD", "MEDIUM"), dry_specs=2, min_stint=8, max_stops=2, step=8, sets={"HARD": 1, "MEDIUM": 1})
    assert only == one
    with pytest.raises(ConfigError, match="no plan"):
        op.enumerate_plans(12, ("HARD", "MEDIUM"), dry_specs=2, min_stint=8, max_stops=1, step=4)


def test_moving_stops_and_telling_plans_apart():
    p = Plan((("MEDIUM", 10), ("HARD", 20), ("SOFT", None)))
    near = op.moved(p, 3, 40, 8)
    assert {q.text for q in near} == {"MEDIUM@10,HARD@23,SOFT", "MEDIUM@13,HARD@23,SOFT"}      # the others break a stint of 8
    assert not op.distinct(p, near[0], 4) and op.distinct(p, Plan((("SOFT", 10), ("HARD", 20), ("SOFT", None))), 4)


def test_objectives():
    assert op.parse_objective("points") == {"points": 1.0} and op.parse_objective("points=1,win=10") == {"points": 1.0, "win": 10.0}
    for bad in ("speed", "win=x", "win=0", "points=-1"):
        with pytest.raises(ConfigError):
            op.parse_objective(bad)
    d = np.zeros((1, 3, 2, len(FEATURES)))
    d[0, :, :, F["position"]] = [[1, 5], [np.nan, 3], [4, np.nan]]
    d[0, :, :, F["points"]] = [[25, 10], [0, 15], [12, 0]]
    assert op.metric(d, "points").tolist() == [[35, 15, 12]]
    assert op.metric(d, "win").tolist() == [[1, 0, 0]] and op.metric(d, "podium").tolist() == [[1, 1, 0]]


def test_the_pool_runs_the_same_races_as_the_evaluator(env, tmp_path):
    f = tmp_path / "s.yaml"
    f.write_text("name: s\ncars:\n  leclerc:\n    stints: SOFT@12,MEDIUM@36,HARD\n    energy: [attack, neutral, save]\n"
                 "  hamilton:\n    stints: HARD@30,MEDIUM\n    contingency: {min_stint_laps: 6, late_compound: soft, late_laps_left: 9}\n",
                 encoding="utf-8")
    st = load_strategy(f)
    ev = evaluate(env.template, env.layers, [env.reference, st], n_simulations=6, master_seed=4)
    ref = tuple(plan_of(c) for c in env.reference.cars)
    cands = [ref, candidate_of(st, env.template, ref)]
    envs = {"lap_time": (env.template, env.layers.resolve())}
    for workers in (1, 2):
        with RacePool(envs, workers) as pool:
            data, neutral = pool.run("lap_time", 4, cands, 0, 6)
            part, _ = pool.run("lap_time", 4, cands, 2, 5)
        assert np.array_equal(data, ev.data, equal_nan=True) and np.array_equal(neutral, ev.neutral)
        assert np.array_equal(part, data[:, 2:5], equal_nan=True)
    other = Strategy("o", "", None, (CarStrategy("norris", (("MEDIUM", 20), ("HARD", None))),), "", "")
    with pytest.raises(ConfigError, match="only the primary"):
        candidate_of(other, env.template, ref)


def test_a_plan_without_rules_ignores_the_races_rules(env):
    st = Strategy("exact", "", None, (CarStrategy("leclerc", (("MEDIUM", 20), ("HARD", None))),), "x.yaml", "0" * 64)
    t, layers = apply_to(st, env.template, env.layers)
    cfg = build_race_config(t, layers.resolve().to_engine_values(None), 1, 0)
    k = t.car_ids.index("ferrari:leclerc")
    assert cfg.policy.sc_min_stint_laps == 8 and cfg.policy_of(k).sc_min_stint_laps is None and not cfg.policy_of(k).red_flag_change


class _StubPool:
    """Points from each plan's planted mean, a shared shock per simulation and a little noise of its own."""

    def __init__(self, means, wins=None):
        self.means, self.wins, self.seen = means, wins or {}, {}

    def run(self, env, seed, cands, start, stop):
        out = np.zeros((len(cands), stop - start, 1, len(FEATURES)))
        shock = np.random.default_rng(1).normal(0, 6, 4096)[start:stop]
        for i, c in enumerate(cands):
            key = c[0].text
            assert self.seen.get(key, 0) == start, "a simulation was run twice, or skipped"
            self.seen[key] = stop
            own = np.random.default_rng(abs(hash(self.means[key])) % 997 + 7).normal(0, 1, 4096)[start:stop]
            out[i, :, 0, F["points"]] = self.means[key] + shock + own
            out[i, :, 0, F["position"]] = 1 if self.wins.get(key) else 9
        return out, np.zeros((len(cands), stop - start), dtype=bool)


def _search(pool, **kw):
    s = op.load_settings(screen_simulations=16, search_simulations=128, **kw)
    rounds = []
    return op.Search(pool, "lap_time", 1, s, {"points": 1.0}, rounds, lambda line: None), rounds


def test_halving_drops_only_what_is_distinguishably_worse():
    plans = [(Plan((("MEDIUM", k), ("HARD", None))),) for k in range(10, 16)]
    text = [c[0].text for c in plans]
    means = dict(zip(text, (10.0, 9.98, 8.0, 5.0, 4.0, 3.0)))
    search, rounds = _search(_StubPool(means, wins={text[5]: True}))
    alive = [c[0].text for c in search.halve(plans, (0,), "t")]
    assert set(alive) == {text[0], text[1], text[5]}          # near-equal ones stay; so does the one that wins more
    assert rounds[0].tested == 6 and rounds[-1].simulations == 128 and all(r.cut_by_budget == 0 for r in rounds)
    again = search.halve(plans[:2], (0,), "again")            # nothing is simulated twice (the stub would refuse)
    assert len(again) == 2


def test_the_budget_cut_is_recorded():
    plans = [(Plan((("MEDIUM", k), ("HARD", None))),) for k in range(10, 30)]
    means = {c[0].text: 10.0 + 1e-4 * i for i, c in enumerate(plans)}
    search, rounds = _search(_StubPool(means), round_budget_races=160)
    search.halve(plans, (0,), "t")
    assert rounds[0].kept == 10 and rounds[0].cut_by_budget > 0 and rounds[1].tested == 10


def test_an_optimisation_is_reproducible_and_reported(env, tmp_path):
    settings = op.load_settings(**SMALL)
    manual = Strategy("mine", "", None, (CarStrategy("leclerc", (("SOFT", 20), ("HARD", None))),), "", "")
    kw = dict(master_seed=9, n_simulations=12, settings=settings, manual=[manual])
    a = op.optimise({"lap_time": env}, workers=1, **kw)
    b = op.optimise({"lap_time": env}, workers=2, **kw)
    assert a.candidates == b.candidates and a.rounds == b.rounds and a.races == b.races
    ea, eb = a.evaluations["lap_time"], b.evaluations["lap_time"]
    assert np.array_equal(ea.data, eb.data, equal_nan=True)
    assert list(a.candidates)[:3] == [REFERENCE, "mine", op.EXACT] and len(a.candidates) >= 4
    one = a.found["lap_time"].by_stops[1]
    assert one in a.candidates.values() and all(p.stops == 1 for p in one)
    assert a.final_seed != 9 and ea.master_seed == a.final_seed                    # judged on numbers the search never saw
    assert a.regret(a.best("lap_time"))["lap_time"] == 0.0 and a.best("lap_time") in a.candidates
    text = render_optimisation(a, {"event": "demo"})
    for part in ("Under the lap-time tyre costs, the best is", "Pareto front", "against mine, the best manual strategy",
                 "leclerc: screen", "leclerc: best 1-stop", "both cars", "Stop windows", "contingency rules alone"):
        assert part in text, part
    st = op.as_strategy("won", a.candidates[a.best("lap_time")], env, "found")
    f = tmp_path / "won.yaml"
    f.write_text(to_yaml(st), encoding="utf-8")
    ref = tuple(plan_of(c) for c in env.reference.cars)
    assert candidate_of(load_strategy(f), env.template, ref) == a.candidates[a.best("lap_time")]
    solo = op.optimise({"lap_time": env}, workers=1, mode="independent", **kw)
    assert not any(r.phase == "both cars" for r in solo.rounds)


def test_the_front_and_the_robust_choice():
    def ev(points, position):
        d = np.zeros((3, 40, 2, len(FEATURES)))
        d[..., F["classified"]] = 1
        for s in range(3):
            d[s, :, :, F["points"]], d[s, :, :, F["position"]] = points[s], position[s]
        return Evaluation(("a", "b", "c"), ("x:1", "x:2"), d, np.zeros((3, 40), bool), 40, 1, 0.95, ("a", "b", "c"))

    o = op.Optimisation({}, op.load_settings(), {"points": 1.0}, "joint", 1, 2, {}, (), {"a": (), "b": (), "c": ()}, (),
                        {"lap_time": ev((10, 9, 4), (4, 1, 9)), "plan_choice": ev((2, 8, 9), (9, 5, 4))}, {}, 0)
    assert o.front("lap_time") == ["a", "b"]                 # a has the points, b the win; c is beaten by both
    assert o.best("lap_time") == "a" and o.best("plan_choice") == "c"
    assert o.robust() == "b" and o.regret("b") == {"lap_time": 2.0, "plan_choice": 2.0}
