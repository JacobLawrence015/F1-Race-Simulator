"""Tyre costs from the plans teams chose, and model v5 (D-054). Every number here is invented test input."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from f1sim.errors import ConfigError
from f1sim.estimation import tyre_choice as tc
from f1sim.estimation.pits import StopFacts
from f1sim.estimation.strategy import enumerate_plans
from f1sim.models.tyre_curves import curve_value

NC = tc.NeutralCosts(25.0, 1.40, 1.35)


def _fit(values: dict[str, float]) -> tc.ChoiceFit:
    full = {"offset.MEDIUM": 0.0, "offset.SOFT": 0.0, "wear.HARD": 0.0, "wear.MEDIUM": 0.0, "wear.SOFT": 0.0,
            "start.MEDIUM": 0.0, "start.SOFT": 0.0, "log_temperature": np.log(5.0), "log_severity_sd": np.log(0.01),
            "stop_premium": 0.0, **values}
    return tc.ChoiceFit(full, 0, 0, float("nan"), True, tc.ChoicePrior({}, {}))


def test_plan_set_is_the_engine_plan_set_and_costs_agree():
    n, mu, loss = 30, 90.0, 21.0
    ps = tc.plan_set(n, min_stint=6, max_stops=2)
    theta = {"offset.MEDIUM": -0.003, "offset.SOFT": -0.007, "wear.HARD": 0.0004, "wear.MEDIUM": 0.0007,
             "wear.SOFT": 0.0012}
    roles = tc.ROLES
    offset = {"HARD": 0.0, "MEDIUM": theta["offset.MEDIUM"] * mu, "SOFT": theta["offset.SOFT"] * mu}
    curve = {r: curve_value(np.arange(n + 41, dtype=float), "linear", (theta[f"wear.{r}"] * mu,)) for r in roles}
    ref = enumerate_plans(n, roles, offset, curve, loss, min_stint=6, max_stops=2)
    assert len(ref) == len(ps.s1)
    cost = tc.plan_costs(ps, _fit(theta), mu, np.full(n + 1, loss), planning=False)
    for c, plan in ref[::97]:
        i = ps.index_of(plan)
        assert ps.plan(i) == plan and cost[i] == pytest.approx(c)
    i = ps.index_of((("MEDIUM", 12), ("HARD", None)))
    assert ps.stops[i] == 1 and ps.xo[i].tolist() == [12, 0] and ps.xw[i].tolist() == [18 * 17 / 2, 12 * 11 / 2, 0]
    assert ps.xb[i].tolist() == [1.0, 0.0]
    assert ps.index_of((("MEDIUM", 3), ("HARD", None))) is None       # a stint under the minimum


def test_start_preference_and_premium_only_shape_the_choice():
    n, mu = 30, 90.0
    ps = tc.plan_set(n, min_stint=6, max_stops=2)
    f = _fit({"start.MEDIUM": -5.0, "stop_premium": 10.0})
    plain, plan = (tc.plan_costs(ps, f, mu, np.full(n + 1, 20.0), planning=p) for p in (False, True))
    expected = plain - 5.0 * (ps.xb[:, 0]) + 10.0 * ps.stops
    assert plan == pytest.approx(expected)
    p = tc.plan_probabilities(ps, f, mu, np.full(n + 1, 20.0))
    assert p.sum() == pytest.approx(1.0)
    u = -plan / 5.0
    assert p == pytest.approx(np.exp(u - u.max()) / np.exp(u - u.max()).sum(), rel=1e-6)   # tiny severity sd


def test_gradient_matches_finite_differences():
    rng = np.random.default_rng(4)
    choices = [_synthetic_race(rng, f"e{i}", n, 20.0 + 2 * i, _TRUE, cars=6) for i, n in enumerate((26, 30))]
    prior = _wide_prior()
    designs = [tc._design(c, 3.0, 6, 2) for c in choices]
    mask = np.ones(len(tc.PARAMS), dtype=bool)
    fixed = np.array([prior.mean[k] for k in tc.PARAMS])
    z = np.concatenate([[1.0, 2.0, 0.3, 0.2, 0.4], [-3.0, -1.0, np.log(4.0), np.log(0.4), 5.0]])
    f0, g = tc._objective(z, designs, prior, mask, fixed)
    for i in range(len(z)):
        h = 1e-5 * max(1.0, abs(z[i]))
        zp, zm = z.copy(), z.copy()
        zp[i] += h
        zm[i] -= h
        num = (tc._objective(zp, designs, prior, mask, fixed)[0] - tc._objective(zm, designs, prior, mask, fixed)[0]) / (2 * h)
        assert g[i] == pytest.approx(num, rel=1e-4, abs=1e-6), tc.PARAMS[i]


_TRUE = {"offset.MEDIUM": -0.003, "offset.SOFT": -0.007, "wear.HARD": 0.0003, "wear.MEDIUM": 0.0006,
         "wear.SOFT": 0.0011, "start.MEDIUM": -8.0, "start.SOFT": -3.0, "log_temperature": np.log(4.0),
         "log_severity_sd": np.log(0.3), "stop_premium": 15.0}


def _wide_prior() -> tc.ChoicePrior:
    mean = {"offset.MEDIUM": -0.002, "offset.SOFT": -0.004, "wear.HARD": 0.0005, "wear.MEDIUM": 0.0005,
            "wear.SOFT": 0.0005, "start.MEDIUM": 0.0, "start.SOFT": 0.0, "log_temperature": np.log(5.0),
            "log_severity_sd": np.log(0.3), "stop_premium": 0.0}
    sd = {"offset.MEDIUM": 0.01, "offset.SOFT": 0.01, "wear.HARD": 0.002, "wear.MEDIUM": 0.002, "wear.SOFT": 0.002,
          "start.MEDIUM": 30.0, "start.SOFT": 30.0, "log_severity_sd": 2.0, "stop_premium": 60.0}
    return tc.ChoicePrior(mean, sd)


def _synthetic_race(rng, event_id: str, n: int, loss: float, true: dict, cars: int) -> tc.PlanChoices:
    """Plans drawn from the choice model itself, with one severity draw for the race."""
    ps = tc.cached_plan_set(n, min_stint=6, max_stops=2)
    s = float(np.exp(np.exp(true["log_severity_sd"]) * rng.standard_normal()))
    f = _fit(true)
    by_lap = np.full(n + 1, loss)
    cost = tc.plan_costs(ps, f, 90.0, by_lap, severity=s)
    u = -cost / np.exp(true["log_temperature"])
    p = np.exp(u - u.max())
    p /= p.sum()
    counts: dict = {}
    for i in rng.choice(len(p), size=cars, p=p):
        plan = ps.plan(int(i))
        counts[plan] = counts.get(plan, 0) + 1
    lane, stat, b = loss + 3.0 - 2.5, 2.5, 3.0
    return tc.PlanChoices(event_id, n, 90.0, lane, stat, (b, b, b), (1.0,) * (n + 1), (), tuple(counts.items()))


def test_fit_recovers_planted_costs():
    rng = np.random.default_rng(11)
    choices = [_synthetic_race(rng, f"e{i}", n, loss, _TRUE, cars=40)
               for i, (n, loss) in enumerate([(26, 18.0), (30, 24.0), (34, 20.0), (28, 28.0), (32, 22.0), (36, 19.0)] * 2)]
    fit = tc.fit_choice(choices, _wide_prior(), min_stint=6, max_stops=2, offset_prior=(3.0, 2.0))
    assert fit.converged and fit.cars == 480 and fit.races == 12 and fit.lane_offset_s == pytest.approx(3.0)
    v = fit.values
    for k in tc.THETA:
        assert v[k] == pytest.approx(_TRUE[k], abs=0.35 * abs(_TRUE[k]) + 1e-4), k
    assert v["start.MEDIUM"] == pytest.approx(-8.0, abs=3.0)
    assert v["stop_premium"] == pytest.approx(15.0, abs=8.0)
    assert fit.temperature_s == pytest.approx(4.0, rel=0.3)
    # the fit is remembered by its inputs
    assert tc.fit_choice(choices, _wide_prior(), min_stint=6, max_stops=2, offset_prior=(3.0, 2.0)) is fit


def test_tyre_values_are_kept_in_compound_order():
    prior = _wide_prior()
    bad = tc.ChoicePrior({**prior.mean, "offset.MEDIUM": 0.002, "offset.SOFT": 0.001, "wear.HARD": -0.0002,
                          "wear.MEDIUM": 0.0009, "wear.SOFT": 0.0004}, prior.sd)
    for choices in ([], [_synthetic_race(np.random.default_rng(2), "e0", 30, 22.0, _TRUE, cars=10)]):
        v = tc.fit_choice(choices, bad, min_stint=6, max_stops=2, offset_prior=(3.0, 2.0)).values
        assert v["offset.SOFT"] <= v["offset.MEDIUM"] + 1e-12 <= 1e-12
        assert 0.0 <= v["wear.HARD"] <= v["wear.MEDIUM"] + 1e-12 <= v["wear.SOFT"] + 2e-12
    with pytest.raises(ValueError, match="as a whole"):
        tc.fit_choice([], prior, min_stint=6, max_stops=2, offset_prior=(3.0, 2.0), free=("offset.SOFT",))


def test_pooled_offset_is_v3_s_rule():
    def race(offsets):
        return tc.PlanChoices("e", 30, 90.0, 22.0, 2.5, tuple(offsets), (1.0,) * 31, (), ())

    assert tc.pooled_offset([], (3.0, 2.0)) == 3.0
    races = [race([4.0, 4.0, 5.0]), race([2.0, 2.0, 2.0, 9.0]), race([30.0, 30.0])]    # the last has too few stops
    assert tc.pooled_offset(races, (3.0, 2.0)) == pytest.approx((3.0 * 2 + 3.0 * 2) / 4)


# --- reading real plans ------------------------------------------------------------------------------

class _View:
    def __init__(self, tables):
        self.tables = tables

    def table(self, name, **_):
        return self.tables[name].copy()


def _race(n, cars, pits, rc, *, finished=None):
    """cars: driver -> [(role, lap_start, lap_end)]; pits: [(driver, lap, lane_s)]."""
    finished = finished or {}
    res = pd.DataFrame({"driver_id": list(cars), "laps_completed": [finished.get(d, n) for d in cars]})
    st = pd.DataFrame([{"driver_id": d, "stint_number": i + 1, "compound_role": r, "lap_start": a, "lap_end": b}
                       for d, stints in cars.items() for i, (r, a, b) in enumerate(stints)])
    pit = pd.DataFrame(pits, columns=["driver_id", "lap_number", "lane_time_s"])
    laps = pd.DataFrame([{"driver_id": d, "lap_number": k, "lap_time_s": 90.0, "is_pit_in": False, "is_pit_out": False}
                         for d in cars for k in range(1, n + 1)])
    t0 = pd.Timestamp("2026-03-01T12:00:00Z")
    rcf = pd.DataFrame([{"lap_number": lap, "time": t0 + pd.Timedelta(minutes=2 * lap), "sequence": i, "kind": kind}
                        for i, (lap, kind) in enumerate(rc)], columns=["lap_number", "time", "sequence", "kind"])
    return _View({"results": res, "stints": st, "pit_stops": pit, "laps": laps, "race_control": rcf})


@pytest.fixture
def stub_stops(monkeypatch):
    import f1sim.estimation.pits as pits

    frame = pd.DataFrame({"team_id": ["t"] * 4, "stationary_s": [2.5] * 4, "lane_s": [22.0] * 4,
                          "lane_loss_s": [19.0] * 4})
    monkeypatch.setattr(pits, "stop_facts", lambda view, event_id: StopFacts(event_id, frame))


def test_plan_choices_reads_the_plans_that_count(stub_stops):
    n = 30
    cars = {
        "a": [("MEDIUM", 1, 12), ("HARD", 13, 30)],
        "b": [("MEDIUM", 1, 9), ("HARD", 10, 30)],                  # stint boundary wrong; the stop is on lap 14
        "c": [("MEDIUM", 1, 2), ("HARD", 3, 30)],
        "d": [("MEDIUM", 1, 8), ("HARD", 9, 15), ("MEDIUM", 16, 22), ("HARD", 23, 30)],
        "e": [("INTERMEDIATE", 1, 10), ("MEDIUM", 11, 30)],
        "f": [("SOFT", 1, 10), ("MEDIUM", 11, 30)],
        "g": [("MEDIUM", 1, 12), ("HARD", 13, 25)],
    }
    pits = [("a", 12, 22.0), ("b", 14, 22.0), ("c", 2, 22.0), ("d", 8, 22.0), ("d", 15, 22.0), ("d", 22, 22.0),
            ("e", 10, 22.0), ("f", 10, 22.0), ("f", 20, 22.0), ("g", 12, 22.0)]
    view = _race(n, cars, pits, [(15, "SC_DEPLOYED"), (17, "SC_IN"), (25, "RED_FLAG")], finished={"g": 25})
    c = tc.plan_choices(view, "x", NC, min_stint=6, max_stops=2)
    assert dict(c.plans) == {(("MEDIUM", 12), ("HARD", None)): 1, (("MEDIUM", 14), ("HARD", None)): 1}
    assert c.dropped == {"stop before lap 4": 1, "more than 2 stops": 1, "wet-weather tyres": 1,
                         "stints and stops disagree": 1}
    assert c.n_laps == 30 and c.lane_s == 22.0 and c.stationary_s == 2.5
    loss = c.loss_by_lap(3.0)
    assert loss[10] == pytest.approx(22.0 - 3.0 + 2.5)
    assert loss[15] == loss[17] == pytest.approx(21.5 - 0.4 * 25) and loss[18] == pytest.approx(21.5)
    assert loss[25] == 0.0                                      # a free change at the red flag


def test_an_early_red_flag_restarts_the_plan(stub_stops):
    n = 30
    cars = {"a": [("SOFT", 1, 2), ("MEDIUM", 3, 15), ("HARD", 16, 30)],    # changed tyres at the red flag
            "b": [("MEDIUM", 1, 15), ("HARD", 16, 30)]}                     # kept them
    pits = [("a", 2, 1800.0), ("a", 15, 22.0), ("b", 2, 1800.0), ("b", 15, 22.0)]
    c = tc.plan_choices(_race(n, cars, pits, [(2, "RED_FLAG")]), "x", NC, min_stint=6, max_stops=2)
    assert c.restart_lap == 2 and c.n_laps == 28 and c.lane_s == 22.0
    assert dict(c.plans) == {(("MEDIUM", 13), ("HARD", None)): 2}


def test_a_wet_race_is_left_out(stub_stops):
    cars = {d: [("WET", 1, 20), ("MEDIUM", 21, 30)] for d in "abc"} | {"d": [("MEDIUM", 1, 15), ("HARD", 16, 30)]}
    c = tc.plan_choices(_race(30, cars, [(d, 20, 22.0) for d in "abc"] + [("d", 15, 22.0)], []), "x", NC,
                        min_stint=6, max_stops=2)
    assert c.plans == () and c.dropped == {"wet race": 4}


# --- model v5 ---------------------------------------------------------------------------------------

def test_v5_config_and_variants(tmp_path):
    from f1sim.estimation.v5 import VARIANTS, load_v5_config

    cfg = load_v5_config()
    assert cfg.lane_offset_prior == (3.0, 2.0) and set(VARIANTS) == {"v5", "v5b", "v5c"}
    bad = tmp_path / "bad.yaml"
    bad.write_text("model_version: v5\npriors: {}\nassumed: {}\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="malformed"):
        load_v5_config(bad)
