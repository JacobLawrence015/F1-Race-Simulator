"""Stage 4a: tyre curves and the engine table, representative laps, race fits and curve selection, model v1
pieces, the common plan, component metrics, and the telemetry freeze.

Every number here is invented test input. Estimators are checked the TESTING.md 5 way: they are run on data
generated from known parameters and must recover them.
"""
from __future__ import annotations

import dataclasses
import json
from datetime import datetime, timedelta, timezone
from itertools import product

import numpy as np
import pandas as pd
import pytest

from tests.conftest import make_config
from f1sim.data.raw_cache import RawCache, Response
from f1sim.data.telemetry import car_data_url, plan_from_frames, run_telemetry
from f1sim.engine.integrity import raise_on_failure
from f1sim.engine.race import simulate_race
from f1sim.errors import ConfigError
from f1sim.estimation import racepace
from f1sim.estimation.laps import representative_laps
from f1sim.estimation.racepace import cross_validate_form, fit_race, select_form
from f1sim.estimation.v1 import best_plan, eb_shrink, pace_sd
from f1sim.models.race import TyreConfig
from f1sim.models.tyre_curves import FORMS, curve_value, n_coefficients

UTC = timezone.utc


# --- tyre curves and the engine's degradation table -------------------------------------------------

def test_curve_forms():
    a = np.array([0.0, 5.0, 20.0])
    assert curve_value(a, "linear", (0.1,)).tolist() == pytest.approx([0.0, 0.5, 2.0])
    assert curve_value(a, "quadratic", (0.1, 0.01)).tolist() == pytest.approx([0.0, 0.75, 6.0])
    assert curve_value(a, "cliff_10", (0.1, 0.2)).tolist() == pytest.approx([0.0, 0.5, 4.0])
    assert curve_value(a, "exp_20", (1.0,))[2] == pytest.approx(np.e - 1)
    assert all(n_coefficients(f) in (1, 2) for f in FORMS)
    with pytest.raises(ValueError):
        curve_value(a, "cubic", (1.0,))
    with pytest.raises(ValueError):
        curve_value(a, "linear", (1.0, 2.0))


def test_engine_table_reproduces_the_linear_path_exactly():
    cfg = make_config(n=6, laps=30, seed=4)
    ages = np.arange(cfg.n_laps + 41, dtype=float)
    table = cfg.tyres.deg_s_per_lap[:, :, None] * ages[None, None, :]
    tyres = TyreConfig(cfg.tyres.compounds, cfg.tyres.is_dry, cfg.tyres.offset_s, np.zeros_like(cfg.tyres.deg_s_per_lap),
                       deg_table_s=table)
    a, b = simulate_race(cfg), simulate_race(dataclasses.replace(cfg, tyres=tyres))
    assert np.array_equal(a.laps.lap_time_s, b.laps.lap_time_s, equal_nan=True)
    assert np.array_equal(a.classification.position, b.classification.position, equal_nan=True)


def test_engine_table_with_a_cliff_changes_only_degradation():
    cfg = make_config(n=4, laps=30, seed=2)
    ages = np.arange(cfg.n_laps + 41, dtype=float)
    lin = cfg.tyres.deg_s_per_lap[:, :, None] * ages[None, None, :]
    cliff = lin + 0.3 * np.maximum(0.0, ages - 10)[None, None, :]
    tyres = TyreConfig(cfg.tyres.compounds, cfg.tyres.is_dry, cfg.tyres.offset_s, np.zeros_like(cfg.tyres.deg_s_per_lap),
                       deg_table_s=cliff)
    res = simulate_race(dataclasses.replace(cfg, tyres=tyres))
    raise_on_failure(res)                                   # integrity checks, including the lap-time sums
    base = simulate_race(cfg)
    extra = res.attribution["tyre_degradation"] - base.attribution["tyre_degradation"]
    assert np.nanmax(extra) > 0 and np.nanmin(extra) >= -1e-12
    with pytest.raises(ConfigError, match="deg_table_s"):
        dataclasses.replace(cfg, tyres=TyreConfig(cfg.tyres.compounds, cfg.tyres.is_dry, cfg.tyres.offset_s,
                                                  cfg.tyres.deg_s_per_lap, deg_table_s=np.zeros((2, 3, 5))))


# --- representative laps ----------------------------------------------------------------------------

T0 = datetime(2026, 7, 1, 13, 0, tzinfo=UTC)


def _session(laps_per_driver=20, drivers=("a", "b"), stop_after=10, lap_s=90.0):
    rows, stints = [], []
    for d in drivers:
        t = T0
        for lap in range(1, laps_per_driver + 1):
            stint = 1 if lap <= stop_after else 2
            rows.append({"session_id": "e:R", "driver_id": d, "lap_number": lap, "lap_start": t, "lap_time_s": lap_s,
                         "is_pit_in": lap == stop_after, "is_pit_out": lap == stop_after + 1, "stint_number": stint})
            t += timedelta(seconds=lap_s)
        stints += [{"driver_id": d, "stint_number": 1, "compound": "C3", "tyre_age_at_start_laps": 0, "lap_start": 1},
                   {"driver_id": d, "stint_number": 2, "compound": "C4", "tyre_age_at_start_laps": 2,
                    "lap_start": stop_after + 1}]
    return pd.DataFrame(rows), pd.DataFrame(stints)


def _rc(rows):
    cols = {"time": [], "kind": [], "flag": [], "sector": [], "scope": []}
    for r in rows:
        for k in cols:
            cols[k].append(r.get(k))
    return pd.DataFrame(cols)


def test_each_lap_filter_removes_what_it_names():
    laps, stints = _session()
    laps.loc[(laps["driver_id"] == "a") & (laps["lap_number"] == 15), "lap_time_s"] = 99.0    # slow lap
    laps.loc[(laps["driver_id"] == "b") & (laps["lap_number"] == 3), "lap_time_s"] = np.nan   # no time
    rc = _rc([{"time": T0 + timedelta(seconds=90 * 5 + 10), "kind": "SC_DEPLOYED"},
              {"time": T0 + timedelta(seconds=90 * 6 + 10), "kind": "SC_IN"}])
    rep = representative_laps("e:R", laps, stints, rc, race=True)
    r = rep.removed
    assert r["no_time"] == 1 and r["pit"] == 4 and r["first_lap"] == 2 and r["slow"] == 1
    # SC from lap 6 to lap 7 plus 120 s: laps 6, 7 and 8 of both cars (b's lap 3 already gone)
    assert r["neutralised"] == 6
    assert rep.total == 40 and len(rep.laps) == 40 - sum(r.values())
    assert set(rep.laps["compound"]) == {"C3", "C4"}
    # tyre age: laps on the set at the start of the lap, from the stint's starting age
    second = rep.laps[(rep.laps["driver_id"] == "a") & (rep.laps["lap_number"] == 13)]
    assert float(second["tyre_age"].iloc[0]) == 2 + (13 - 11)


def test_yellow_low_grip_wet_and_short_stints():
    laps, stints = _session(drivers=("a",))
    stints.loc[stints["stint_number"] == 2, "compound"] = "INTERMEDIATE"
    rc = _rc([{"time": T0 + timedelta(seconds=90 * 3 + 5), "flag": "YELLOW", "sector": 4, "scope": "Sector"},
              {"time": T0 + timedelta(seconds=90 * 3 + 60), "flag": "CLEAR", "sector": 4, "scope": "Sector"},
              {"time": T0 + timedelta(seconds=90 * 6 + 5), "kind": "LOW_GRIP_ON"},
              {"time": T0 + timedelta(seconds=90 * 7 + 5), "kind": "LOW_GRIP_OFF"}])
    rep = representative_laps("e:R", laps, stints, rc, race=False)
    assert rep.removed["yellow"] == 1 and rep.removed["low_grip"] == 2 and rep.removed["not_dry"] == 9
    assert rep.removed["first_lap"] == 0      # practice and qualifying: lap 1 is not removed as such
    short = representative_laps("e:R", laps.head(5), stints, _rc([]), race=True)   # lap 1 goes; 4 left < 5
    assert short.removed["first_lap"] == 1 and short.removed["short_stint"] == 4 and len(short.laps) == 0


# --- race fits: planted parameters are recovered -----------------------------------------------------

def _synthetic_race(form="linear", seed=0, n_teams=5, laps=50, stop=25, noise=0.15, one_compound_per_team=False):
    rng = np.random.default_rng(seed)
    drivers = [f"d{i}" for i in range(2 * n_teams)]
    team = {d: f"t{i // 2}" for i, d in enumerate(drivers)}
    effect = {d: float(rng.normal(0, 0.6)) for d in drivers}
    offset = {"C3": 0.0, "C4": -0.4}
    coefs = {"C3": (0.05, 0.10), "C4": (0.08, 0.15)} if form.startswith("cliff") else {"C3": (0.05,), "C4": (0.08,)}
    trend = -0.05
    rows = []
    for k, d in enumerate(drivers):
        if one_compound_per_team:
            plan = [("C3" if int(team[d][1:]) % 2 else "C4", 1, laps)]
        else:
            first = "C3" if k % 2 else "C4"
            plan = [(first, 1, stop), ("C4" if first == "C3" else "C3", stop + 1, laps)]
        for stint, (c, a0, a1) in enumerate(plan, start=1):
            for lap in range(a0, a1 + 1):
                age = lap - a0
                t = 90 + effect[d] + offset[c] + curve_value(np.array([age]), form, coefs[c])[0] + trend * lap
                rows.append({"driver_id": d, "stint_number": stint, "compound": c, "tyre_age": float(age),
                             "lap_number": lap, "lap_time_s": t + rng.normal(0, noise)})
    med = float(np.median(list(effect.values())))
    return pd.DataFrame(rows), team, {d: e - med for d, e in effect.items()}, offset, coefs, trend


def test_race_fit_recovers_planted_parameters():
    laps, team, effect, offset, coefs, trend = _synthetic_race()
    fit = fit_race("x:R", laps, team)
    for d, e in effect.items():
        assert fit.driver_effect[d] == pytest.approx(e, abs=0.06)
    assert fit.compound_offset["C4"] == pytest.approx(offset["C4"], abs=0.08)
    assert fit.deg["C3"][0] == pytest.approx(coefs["C3"][0], abs=0.01)
    assert fit.deg["C4"][0] == pytest.approx(coefs["C4"][0], abs=0.01)
    assert fit.trend_s_per_lap == pytest.approx(trend, abs=0.01)
    assert fit.residual_sd_all == pytest.approx(0.15, abs=0.03)
    for t in set(team.values()):
        assert fit.team_effect[t] == pytest.approx(np.mean([fit.driver_effect[d] for d in team if team[d] == t]))


def test_a_compound_run_by_one_team_does_not_absorb_its_pace():
    """A sprint: nobody stops, so compound and team cannot be separated; the ridge keeps the pace with
    the drivers (D-044)."""
    laps, team, effect, offset, *_ = _synthetic_race(one_compound_per_team=True, laps=20, seed=3)
    fit = fit_race("x:S", laps, team)
    assert abs(fit.compound_offset.get("C4", 0.0)) < 0.01
    used = laps.groupby("driver_id")["compound"].first().to_dict()
    expected = {d: effect[d] + offset[used[d]] for d in effect}          # pace as seen: driver + compound
    e = np.array([expected[d] for d in sorted(expected)]); e -= e.mean()
    f = np.array([fit.driver_effect[d] for d in sorted(expected)]); f -= f.mean()
    assert np.max(np.abs(e - f)) < 0.1


def test_cross_validation_picks_the_curve_that_generated_the_data():
    lin = _synthetic_race("linear", seed=5)[0]
    cliff = _synthetic_race("cliff_10", seed=6)[0]
    form_lin, _ = select_form([{f: cross_validate_form(lin, f) for f in ("linear", "quadratic", "cliff_10")}])
    form_cliff, pooled = select_form([{f: cross_validate_form(cliff, f) for f in ("linear", "quadratic", "cliff_10")}])
    assert form_lin == "linear"
    assert form_cliff == "cliff_10" and pooled["cliff_10"] < pooled["linear"]


# --- model v1 pieces --------------------------------------------------------------------------------

def test_cross_validation_equals_a_design_built_for_every_fold():
    """The shared design (D-067) gives, bit for bit, what building each fold's design from its own laps gives."""
    df = _synthetic_race(seed=3, noise=0.3)[0]
    df = df.sample(frac=1.0, random_state=1)                                    # the row order must not matter to the comparison
    for form in FORMS:
        err, weight = [], []
        for (drv, stint), held in df.groupby(["driver_id", "stint_number"]):
            train = df.drop(held.index)
            if drv not in set(train["driver_id"]) or not set(held["compound"]) <= set(train["compound"]):
                continue
            drivers, comps = tuple(sorted(train["driver_id"].unique())), racepace._sorted_compounds(train["compound"])
            beta = racepace._solve(racepace._design(train, form, drivers, comps), train["lap_time_s"].to_numpy(float), len(drivers), len(comps))
            e = held["lap_time_s"].to_numpy(float) - racepace._design(held, form, drivers, comps) @ beta
            err.append(float(np.mean(e * e)))
            weight.append(len(held))
        assert len(err) > 5 and cross_validate_form(df, form)[0] == float(np.average(err, weights=np.array(weight, float)))


def test_empirical_bayes_shrinks_small_groups_more():
    rng = np.random.default_rng(1)
    groups = {"many": list(0.5 + rng.normal(0, 1, 40)), "few": [0.5 + rng.normal(0, 1)],
              **{f"g{i}": list(rng.normal(0, 1, 10) + rng.normal(0, 0.8)) for i in range(8)}}
    out = eb_shrink(groups)
    raw = {g: float(np.mean(v)) for g, v in groups.items()}
    ratio = {g: out[g] / raw[g] for g in ("many", "few") if raw[g] != 0}
    assert 0 <= ratio["few"] < ratio["many"] <= 1
    same = eb_shrink({"a": [1.0, 1.0], "b": [1.0, 1.0]})       # no spread between groups: tau^2 = 0
    assert same == {"a": 0.0, "b": 0.0}
    assert pace_sd([], (0.002, 22), (0.001, 22))[:2] == pytest.approx((0.002, 0.001))


def _plan_cost(plan, n_laps, offset, curve, loss):
    cost, start = 0.0, 0
    for role, end in plan:
        end = n_laps if end is None else end
        n = end - start
        cost += sum(offset[role] + curve[role][a] for a in range(n))
        start = end
    return cost + loss * (len(plan) - 1)


def test_best_plan_is_the_brute_force_optimum():
    n, m, loss = 30, 5, 20.0
    roles = ("HARD", "MEDIUM", "SOFT")
    offset = {"HARD": 0.0, "MEDIUM": -0.5, "SOFT": -1.0}
    curve = {r: np.arange(n + 1) * k for r, k in zip(roles, (0.05, 0.15, 0.45))}
    plan, cost = best_plan(n, roles, offset, curve, loss, min_stint=m, max_stops=2)
    brute = []
    for r1, r2 in product(roles, repeat=2):
        if r1 != r2:
            brute += [_plan_cost(((r1, s), (r2, None)), n, offset, curve, loss) for s in range(m, n - m + 1)]
    for r1, r2, r3 in product(roles, repeat=3):
        if len({r1, r2, r3}) > 1:
            brute += [_plan_cost(((r1, a), (r2, b), (r3, None)), n, offset, curve, loss)
                      for a in range(m, n) for b in range(a + m, n - m + 1)]
    assert cost == pytest.approx(min(brute)) == pytest.approx(_plan_cost(plan, n, offset, curve, loss))
    assert len({r for r, _ in plan}) >= 2
    with pytest.raises(ConfigError):
        best_plan(8, roles, offset, curve, loss, min_stint=5, max_stops=2)


# --- component metrics ---------------------------------------------------------------------------------

def test_component_metrics_are_zero_for_laps_made_by_the_model_itself():
    from types import SimpleNamespace

    from f1sim.estimation.history import RaceFacts
    from f1sim.estimation.laps import RepresentativeLaps
    from f1sim.validation.components import component_metrics, predicted_laps

    cfg = make_config(n=4, laps=30, seed=1)
    entries = [SimpleNamespace(driver_id=c.split(":")[1], team_id=c.split(":")[0]) for c in cfg.cars.car_ids]
    template = SimpleNamespace(entries=entries)
    rows = []
    for i, e in enumerate(entries):
        for lap in range(2, 30):
            age = float(lap - 2)
            t = (cfg.pace.reference_lap_s + cfg.pace.car_offset_s[i] + cfg.pace.driver_offset_s[i]
                 + cfg.tyres.offset_s[i, 1] + cfg.tyres.deg_s_per_lap[i, 1] * age
                 + cfg.fuel.time_per_kg_s[i] * (cfg.fuel.start_kg[i] - cfg.fuel.burn_kg_per_lap[i] * (lap - 1)))
            rows.append({"driver_id": e.driver_id, "stint_number": 1, "compound": "C4", "tyre_age": age,
                         "lap_number": lap, "lap_time_s": t})
    laps = pd.DataFrame(rows)
    facts = RaceFacts("x", 1, T0, {e.driver_id: e.team_id for e in entries}, {}, {"HARD": "C5", "MEDIUM": "C4", "SOFT": "C3"},
                      RepresentativeLaps("x:R", laps, {}, len(laps)))
    pred = predicted_laps(cfg, template, facts)
    assert np.allclose(pred["pred_s"], pred["lap_time_s"])
    m = component_metrics(cfg, template, facts)
    assert m["lap_mae"] == pytest.approx(0, abs=1e-9) and m["stint_mae"] == pytest.approx(0, abs=1e-9)
    assert np.isnan(m["team_pace_mae"])            # no post-race fit given


# --- telemetry freeze --------------------------------------------------------------------------------

def test_telemetry_plan_and_download_with_a_fake_transport(tmp_path):
    events = pd.DataFrame({"event_id": ["e1", "e2", "e3"], "round": [1, 2, 3], "completed": [True, True, pd.NA]})
    sessions = pd.DataFrame({"session_id": ["e1:Q", "e1:R", "e1:FP1", "e2:R", "e3:R"], "event_id": ["e1", "e1", "e1", "e2", "e3"],
                             "session_code": ["Q", "R", "FP1", "R", "R"], "openf1_session_key": [11, 12, 10, 22, 32]})
    entries = pd.DataFrame({"session_id": ["e1:Q", "e1:Q", "e1:R", "e2:R"], "driver_id": ["a", "b", "a", "a"],
                            "car_number": [16, 44, 16, 16]})
    reqs = plan_from_frames(events, sessions, entries, session_codes=("Q", "R"), exclude={"e2"})
    assert [r.url for r in reqs] == [car_data_url(11, 16), car_data_url(11, 44), car_data_url(12, 16)]
    body = json.dumps([{"date": "2026-07-01T13:00:00Z", "speed": 300}]).encode()
    calls = []

    def transport(url, headers, timeout):
        calls.append(url)
        return Response(200, {"Content-Type": "application/json"}, body)

    rep = run_telemetry(tmp_path, reqs, limit=2, transport_factory=lambda: transport, sleep=lambda s: None,
                        progress=lambda s: None)
    assert rep.report.downloaded == 2 and len(calls) == 2 and rep.served_bytes == 2 * len(body)
    assert RawCache(tmp_path / "raw").has("openf1", reqs[0].url)
    again = run_telemetry(tmp_path, reqs, offline=True, progress=lambda s: None)
    assert again.report.already_cached == 2 and len(again.report.not_cached) == 1 and len(calls) == 2
