"""Stage 5a: non-starts, retirements, Safety Cars, VSCs and red flags (D-050), and the v2 estimates.

Every number here is invented test input. The brief asks that "Safety cars compress the field"; that is
`test_safety_car_compresses_the_field_and_nobody_passes`.
"""
from __future__ import annotations

import dataclasses

import numpy as np
import pytest

from f1sim.engine.integrity import check_integrity, raise_on_failure
from f1sim.engine.race import simulate_race
from f1sim.errors import ConfigError
from f1sim.estimation.incidents import IncidentFacts, estimate
from f1sim.estimation.v2 import load_v2_config
from f1sim.models.race import (
    DNS, GREEN, RED_FLAG, RETIRED, SAFETY_CAR, VSC, CarPlan, IncidentConfig, result_hash,
)
from tests.conftest import make_config


def incidents(n, *, hazard=0.0, lap1=0.0, dns=0.0, p_sc=0.0, p_vsc=0.0, p_red=0.0, rates=(0.0, 0.0, 0.0),
              sc_laps=(4,), vsc_laps=(2,), forced=(), sc_ratio=1.4, vsc_ratio=1.35, catchup=1.2, queue=1.0,
              restart=0.25, bypass=25.0):
    as_list = lambda x: list(x) if isinstance(x, (list, tuple)) else [x] * n  # noqa: E731
    return IncidentConfig(as_list(hazard), as_list(lap1), as_list(dns), p_sc, p_vsc, p_red, *rates, sc_laps, vsc_laps,
                          sc_ratio, vsc_ratio, catchup, queue, restart, bypass, tuple(forced))


def with_incidents(cfg, inc):
    return dataclasses.replace(cfg, incidents=inc)


def late_stop_plans(n, laps):
    return [CarPlan(1, 0, ((laps - 5, 2),)) for _ in range(n)]


def test_zero_incidents_change_nothing_but_the_track_status():
    cfg = make_config(n=8, laps=30, seed=5)
    a = simulate_race(cfg)
    b = simulate_race(with_incidents(cfg, incidents(8)))
    raise_on_failure(b)
    assert np.array_equal(a.laps.lap_time_s, b.laps.lap_time_s, equal_nan=True)
    assert np.array_equal(a.classification.position, b.classification.position, equal_nan=True)
    assert [(e.kind, e.car_index, e.lap) for e in a.events] == [(e.kind, e.car_index, e.lap) for e in b.events]
    assert a.track_status is None and np.all(b.track_status == GREEN)
    assert np.nanmax(np.abs(b.attribution["neutralisation"])) == 0.0
    assert result_hash(a) != result_hash(b)          # the track status is part of the hash when present


def test_safety_car_compresses_the_field_and_nobody_passes():
    n, laps = 10, 30
    cfg = make_config(n=n, laps=laps, seed=2, car_offset=[0.6 * i for i in range(n)], noise_sd=0.1,
                      plans=late_stop_plans(n, laps))
    res = simulate_race(with_incidents(cfg, incidents(n, forced=[("SC", 10, 4)])))
    raise_on_failure(res)                                       # includes check 11: no order change under it
    assert res.track_status[9:13].tolist() == [SAFETY_CAR] * 4 and res.track_status[13] == GREEN
    cum = res.laps.cumulative_time_s
    before = np.sort(cum[:, 8])
    after = np.sort(cum[:, 12])
    assert after[-1] - after[0] < 0.5 * (before[-1] - before[0])
    assert np.diff(after) == pytest.approx(np.full(n - 1, 1.0))    # a queue, one gap apart
    assert np.array_equal(np.argsort(cum[:, 8]), np.argsort(cum[:, 12]))
    assert np.all(res.attribution["neutralisation"][:, 9:13] > 0)
    kinds = [(e.kind, e.lap) for e in res.events if e.kind.startswith("SC")]
    assert kinds == [("SC_START", 10), ("SC_END", 14)]


def test_vsc_holds_the_gaps():
    n, laps = 8, 25
    cfg = make_config(n=n, laps=laps, seed=3, car_offset=[0.4 * i for i in range(n)], plans=late_stop_plans(n, laps))
    res = simulate_race(with_incidents(cfg, incidents(n, forced=[("VSC", 8, 3)])))
    raise_on_failure(res)
    cum = res.laps.cumulative_time_s
    assert cum[:, 9] - cum[:, 9].min() == pytest.approx(cum[:, 6] - cum[:, 6].min())   # VSC laps 8-10
    lap_times = res.laps.lap_time_s[:, 7:10]
    assert np.ptp(lap_times, axis=0) == pytest.approx(np.zeros(3))         # one common lap time


def test_red_flag_resets_the_gaps():
    n, laps = 8, 25
    cfg = make_config(n=n, laps=laps, seed=4, car_offset=[0.5 * i for i in range(n)], plans=late_stop_plans(n, laps))
    res = simulate_race(with_incidents(cfg, incidents(n, forced=[("RED", 12, 1)])))
    raise_on_failure(res)
    assert res.track_status[11] == RED_FLAG and res.track_status[12] == GREEN
    end = np.sort(res.laps.cumulative_time_s[:, 11])
    assert np.diff(end) == pytest.approx(np.full(n - 1, 0.25))
    assert np.array_equal(np.argsort(res.laps.cumulative_time_s[:, 10]), np.argsort(res.laps.cumulative_time_s[:, 11]))
    assert any(e.kind == "RED_FLAG" and e.lap == 12 for e in res.events)
    assert not res.laps.overtake[:, 11:13].any()


def test_retirement_and_non_start():
    n, laps = 6, 20
    cfg = make_config(n=n, laps=laps, seed=1)
    hazard = [0.0] * n
    hazard[2] = 1.0                          # retires on lap 2, its first lap after lap 1
    dns = [0.0] * n
    dns[4] = 1.0
    res = simulate_race(with_incidents(cfg, incidents(n, hazard=hazard, dns=dns)))
    raise_on_failure(res)
    c = res.classification
    assert c.finish_status[2] == RETIRED and c.laps_completed[2] == 1 and not c.classified[2]
    assert c.finish_status[4] == DNS and c.laps_completed[4] == 0 and np.isnan(c.total_time_s[4])
    assert np.isnan(c.position[2]) and np.isnan(c.position[4]) and c.points[2] == c.points[4] == 0
    assert sorted(c.position[~np.isnan(c.position)].astype(int).tolist()) == [1, 2, 3, 4]
    assert ("RETIREMENT", 2, 2) in [(e.kind, e.car_index, e.lap) for e in res.events]
    assert ("DNS", 4) in [(e.kind, e.car_index) for e in res.events]
    assert res.laps.completed[2].sum() == 1 and not res.laps.completed[4].any()
    assert np.isnan(res.laps.lap_time_s[2, 1:]).all()


def test_late_retirement_is_classified():
    n, laps = 6, 20
    cfg = make_config(n=n, laps=laps, seed=1)
    for seed in range(200):                  # find a race where car 0 stops on the last lap
        c = dataclasses.replace(cfg, simulation_index=seed)
        res = simulate_race(with_incidents(c, incidents(n, hazard=[0.05] + [0.0] * (n - 1))))
        if res.classification.laps_completed[0] == laps - 1:
            break
    else:
        pytest.fail("no simulation stopped car 0 on the last lap")
    raise_on_failure(res)
    assert res.classification.finish_status[0] == RETIRED and res.classification.classified[0]
    assert res.classification.position[0] == n                  # behind every car that finished


def test_retirement_brings_out_a_safety_car_next_lap():
    n, laps = 6, 20
    cfg = make_config(n=n, laps=laps, seed=1, plans=late_stop_plans(n, laps))
    hazard = [0.0] * n
    hazard[5] = 1.0
    res = simulate_race(with_incidents(cfg, incidents(n, hazard=hazard, p_sc=1.0, sc_laps=(3,))))
    raise_on_failure(res)
    assert res.track_status[:6].tolist() == [GREEN, GREEN, SAFETY_CAR, SAFETY_CAR, SAFETY_CAR, GREEN]


def test_pit_stop_under_a_safety_car_is_cheaper():
    n, laps = 4, 20
    plans = [CarPlan(1, 0, ((11, 2),)) for _ in range(n)]
    cfg = make_config(n=n, laps=laps, seed=1, plans=plans, lane_loss=21.0)
    green = simulate_race(with_incidents(cfg, incidents(n)))
    sc = simulate_race(with_incidents(cfg, incidents(n, forced=[("SC", 10, 4)])))
    vsc = simulate_race(with_incidents(cfg, incidents(n, forced=[("VSC", 10, 4)])))
    for r in (green, sc, vsc):
        raise_on_failure(r)
    assert green.attribution["pit_lane"][:, 10] == pytest.approx([21.0] * n)
    assert sc.attribution["pit_lane"][:, 10] == pytest.approx([21.0 - 0.4 * 25.0] * n)
    assert vsc.attribution["pit_lane"][:, 10] == pytest.approx([21.0 - 0.35 * 25.0] * n)


def test_incident_races_pass_integrity():
    rng = np.random.default_rng(7)
    seen = set()
    for sim in range(150):
        n, laps = 8, 25
        slow = [0.2 * i for i in range(n - 2)] + [4.0, 9.0]            # one and two laps down by the end
        cfg = make_config(n=n, laps=laps, seed=sim % 13, sim=sim, car_offset=slow)
        inc = incidents(n, hazard=list(rng.uniform(0, 0.03, n)), lap1=0.03, dns=0.03, p_sc=0.3, p_vsc=0.3, p_red=0.2,
                        rates=(0.5, 0.5, 0.5), sc_laps=(2, 4, 6), vsc_laps=(1, 2))
        res = simulate_race(with_incidents(cfg, inc))
        raise_on_failure(res)
        seen |= set(res.track_status.tolist())
        seen |= {"retired"} if RETIRED in res.classification.finish_status else set()
    assert {GREEN, SAFETY_CAR, VSC, RED_FLAG, "retired"} <= seen


def test_every_car_stopping_is_handled():
    n, laps = 4, 10
    cfg = make_config(n=n, laps=laps, seed=1)
    res = simulate_race(with_incidents(cfg, incidents(n, hazard=1.0)))
    raise_on_failure(res)
    assert all(s == RETIRED for s in res.classification.finish_status)
    assert (res.classification.laps_completed == 1).all()


def test_check_11_catches_a_pass_under_the_safety_car():
    n, laps = 6, 20
    cfg = with_incidents(make_config(n=n, laps=laps, seed=1, car_offset=[0.5 * i for i in range(n)],
                                     plans=late_stop_plans(n, laps)), incidents(n, forced=[("SC", 8, 3)]))
    res = simulate_race(cfg)
    raise_on_failure(res)
    cum = res.laps.cumulative_time_s.copy()
    a, b = np.argsort(cum[:, 8])[:2]
    cum[[a, b], 8] = cum[[b, a], 8]
    tampered = dataclasses.replace(res, laps=dataclasses.replace(res.laps, cumulative_time_s=cum))
    outcome = {o.check: o for o in check_integrity(cfg, tampered)}["11_neutralised_order"]
    assert outcome.status == "failed"


def test_incident_config_validation():
    with pytest.raises(ConfigError, match="sum above 1"):
        incidents(2, p_sc=0.6, p_vsc=0.5)
    with pytest.raises(ConfigError, match="catchup"):
        incidents(2, sc_ratio=1.2, catchup=1.3)
    with pytest.raises(ConfigError, match="probabilities"):
        incidents(2, hazard=1.5)
    with pytest.raises(ConfigError, match="unknown kind"):
        incidents(2, forced=[("YELLOW", 3, 1)])
    with pytest.raises(ConfigError):
        with_incidents(make_config(n=2, laps=10), incidents(2, forced=[("SC", 11, 1)]))


# --- the v2 estimates -------------------------------------------------------------------------------

def facts(event, *, laps=50, rets=None, lap1=0, dns=0, periods=(), matched=None, ratios=None):
    teams = ("a", "b")
    return IncidentFacts(event, laps, 20 - dns, dns, lap1, dict(rets or {}), {t: 10 * laps for t in teams},
                         list(periods), {"SC": 0, "VSC": 0, "RED": 0, **(matched or {})}, ratios or {"SC": [], "VSC": []})


def test_estimate_shrinks_toward_priors_and_the_field():
    cfg = load_v2_config()
    none = estimate([], ["a", "b"], cfg)
    p0, _ = cfg.p("field_hazard_per_lap")
    assert none.field_hazard == pytest.approx(p0) and none.hazard_by_team["a"][0] == pytest.approx(p0)
    assert none.sc_laps == cfg.default_durations["SC"] and none.races == 0
    hist = [facts(f"e{i}", rets={"a": 3}, lap1=1, periods=[("SC", 10, 4), ("VSC", 20, 2)], matched={"SC": 1},
                  ratios={"SC": [1.5], "VSC": [1.3]}) for i in range(4)]
    est = estimate(hist, ["a", "b"], cfg)
    w0 = cfg.p("field_hazard_per_lap")[1]
    assert est.field_hazard == pytest.approx((12 + p0 * w0) / (4000 + w0))
    assert est.hazard_by_team["a"][0] > est.field_hazard > est.hazard_by_team["b"][0]
    assert est.sc_laps == (4, 4, 4, 4) and est.vsc_laps == (2, 2, 2, 2)
    pp, pw = cfg.p("p_sc_given_retirement")
    assert est.p_given_retirement["SC"] == pytest.approx((4 + pp * pw) / (16 + pw))
    ip, iw = cfg.p("rate_vsc_per_race")
    assert est.independent_rate["VSC"] == pytest.approx((4 + ip * iw) / (4 + iw))
    assert 1.4 < est.ratios["SC"] < 1.5
    doubled = estimate(hist, ["a", "b"], cfg, {"SC": 2.0, "VSC": 1.0, "RED": 1.0})
    assert doubled.independent_rate["SC"] == pytest.approx(2 * est.independent_rate["SC"])
    field = estimate(hist, ["a", "b"], cfg, team_hazards=False)
    assert field.hazard_by_team["a"][0] == field.hazard_by_team["b"][0]
    quiet = estimate(hist, ["a", "b"], cfg, neutralisations=False)
    assert sum(quiet.p_given_retirement.values()) == 0 and sum(quiet.independent_rate.values()) == 0


def test_assembled_incident_config(demo):
    from f1sim.estimation.incidents import IncidentEstimate
    from f1sim.estimation.v2 import incident_params
    from f1sim.config.layers import LayeredParameters
    from f1sim.experiments.assemble import build_race_config

    teams = sorted({e.team_id for e in demo.template.entries})
    est = IncidentEstimate({t: (0.002, 0.004) for t in teams}, 0.002, 0.02, 0.01, {"SC": 0.2, "VSC": 0.1, "RED": 0.05},
                           {"SC": 0.3, "VSC": 0.4, "RED": 0.1}, (3, 5), (1, 2), {"SC": 1.38, "VSC": 1.33},
                           {"SC": 1.0, "VSC": 1.0, "RED": 1.0}, 0, 5)
    extra_e, extra_d = incident_params(est, load_v2_config(), teams, "snap", "test")
    layers = LayeredParameters(demo.layers.defaults + tuple(extra_d), demo.layers.estimated + tuple(extra_e),
                               demo.layers.overrides)
    params = layers.resolve()
    point = build_race_config(demo.template, params.to_engine_values(None), 1, 0)
    assert point.incidents is not None and point.incidents.sc_laps == (3, 5)
    assert point.incidents.hazard_per_lap.tolist() == [0.002] * len(demo.template.entries)
    draw = {name: -5.0 for name in params.uncertain_names()}             # a draw far below 0 is clipped to 0
    low = build_race_config(demo.template, params.to_engine_values(draw), 1, 0)
    assert (low.incidents.hazard_per_lap == 0.0).all()
    raise_on_failure(simulate_race(point))


def test_neutral_periods_end_at_their_message_a_red_flag_or_the_next_deployment():
    import pandas as pd

    from f1sim.estimation.incidents import neutral_periods

    t = pd.Timestamp("2026-01-01T12:00:00Z")
    rows = [(1, 0, 5, "SC_DEPLOYED"), (2, 400, 8, "SC_IN"),             # 5..8: 4 laps
            (3, 900, 15, "VSC_DEPLOYED"), (4, 1000, 17, "SC_DEPLOYED"),  # VSC 15..16, taken over by the SC
            (5, 1200, 18, "RED_FLAG"), (6, 3000, 25, "SC_IN"),         # that SC ends at the red flag: 1 lap
            (7, 3100, 30, "VSC_DEPLOYED"), (8, 3150, None, "VSC_ENDING")]
    rc = pd.DataFrame({"sequence": [r[0] for r in rows], "time": [t + pd.Timedelta(seconds=r[1]) for r in rows],
                       "lap_number": pd.array([r[2] for r in rows], dtype="Int16"), "kind": [r[3] for r in rows]})
    got = [(k, lap, n, red) for k, lap, n, _, _, red in neutral_periods(rc)]
    assert got == [("SC", 5, 4, False), ("VSC", 15, 2, False), ("SC", 17, 1, True), ("RED", 18, 1, False),
                   ("VSC", 30, 1, False)]


def test_a_lapped_car_cannot_retire_after_the_flag():
    from f1sim.engine.race import draw_random_inputs
    from f1sim.models.race import LAPPED

    n, laps = 10, 30
    hazard = [0.0] * 5 + [0.03] * 5
    base = make_config(n=n, laps=laps, seed=9, car_offset=[0.1 * i for i in range(5)] + [4.0 + 0.3 * i for i in range(5)])
    would_have = 0
    for sim in range(200):
        cfg = with_incidents(dataclasses.replace(base, simulation_index=sim), incidents(n, hazard=hazard))
        res = simulate_race(cfg)
        raise_on_failure(res)                                   # check 4: nobody retires after the flag
        u = draw_random_inputs(cfg).reliability_u
        c = res.classification
        for i in range(5, n):
            done = int(c.laps_completed[i])
            if c.finish_status[i] == LAPPED and u[i, done + 1] < hazard[i]:
                would_have += 1                                 # its next lap would have drawn a failure
    assert would_have > 0


def _moving_flag(y):
    """A Safety Car on the last lap, whose pace is the median car's, and a lapped car that would retire on it after the
    flag. Without that retirement the median is slower, so the flag falls later. `y` is the pace of the other lapped cars."""
    from f1sim.engine.race import draw_random_inputs

    n, laps = 5, 20
    cfg = with_incidents(make_config(n=n, laps=laps, noise_sd=0.0, car_offset=[0.0, 0.2, y - 0.3, y, y + 2.0], plans=late_stop_plans(n, laps)),
                         incidents(n, hazard=[0.0] * 4 + [0.5], forced=[("SC", laps, 1)]))
    rnd = draw_random_inputs(cfg)
    u = np.ones_like(rnd.reliability_u)
    u[4, laps] = 0.0
    return cfg, dataclasses.replace(rnd, reliability_u=u)


def test_a_race_is_run_again_until_its_flag_stops_moving():
    """D-061. A car that starts its last lap between the first flag time and the final one is still racing."""
    from f1sim.engine.race import _assemble, _run_laps

    cfg, rnd = _moving_flag(7.1)
    first = _run_laps(cfg, rnd, flag_time=None)
    second = _run_laps(cfg, rnd, flag_time=first.flag_time)
    assert first.flag_time <= second.start[3, -1] < second.flag_time
    failed = {o.check for o in check_integrity(cfg, _assemble(cfg, second)) if o.status == "failed"}
    assert failed == {"11_neutralised_order"}                   # one re-run is not enough: car 3 ignores the queue
    res = simulate_race(cfg, rnd)
    raise_on_failure(res)
    end = res.laps.cumulative_time_s[:, -1]
    assert end[3] >= end[2] + 1.0 and second.cross[3, -1] < second.cross[2, -1]      # at least a queue gap behind; it had passed


def test_a_flag_that_cannot_settle_still_ends():
    """The retiring car itself starts between the two flag times: whichever is given, the other is found (D-061)."""
    from f1sim.engine.race import _run_laps

    cfg, rnd = _moving_flag(5.0)
    a = _run_laps(cfg, rnd, flag_time=None).flag_time
    b = _run_laps(cfg, rnd, flag_time=a).flag_time
    assert a < b and _run_laps(cfg, rnd, flag_time=b).flag_time == a
    res = simulate_race(cfg, rnd)                               # the later flag holds, and that car finishes its lap
    raise_on_failure(res)
    leader_end = res.laps.cumulative_time_s[0, -1]
    assert leader_end == b and res.laps.cumulative_time_s[4, -2] < b and not [e for e in res.events if e.kind == "RETIREMENT"]


def test_a_red_flag_restart_keeps_lapped_cars_lapped():
    n, laps = 6, 20
    cfg = make_config(n=n, laps=laps, seed=2, car_offset=[0.2 * i for i in range(5)] + [14.0],
                      plans=late_stop_plans(n, laps))
    res = simulate_race(with_incidents(cfg, incidents(n, forced=[("RED", laps - 1, 1)])))
    raise_on_failure(res)                     # check 3: no gap in the lapped car's laps
    assert res.classification.laps_completed[5] <= laps - 2
    end = np.sort(res.laps.cumulative_time_s[:5, laps - 2])
    assert np.diff(end) == pytest.approx(np.full(4, 0.25))     # the lead-lap cars are re-spaced
