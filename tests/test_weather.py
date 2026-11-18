"""Stage 5d: rain, track wetness, tyre families and the crossover (D-055). Every number here is invented test input."""
from __future__ import annotations

import dataclasses

import numpy as np
import pytest

from f1sim.engine.integrity import raise_on_failure
from f1sim.engine.race import draw_random_inputs, simulate_race, weather_path
from f1sim.errors import ConfigError
from f1sim.models.race import DSQ, INTERMEDIATE, RETIRED, SLICK, WET, CarPlan, IncidentConfig, TyreConfig, WeatherConfig
from tests.conftest import make_config

COMPOUNDS = ("SOFT", "MEDIUM", "HARD", "INTERMEDIATE", "WET")
I_INTER, I_WET = 3, 4
BASE, SLOPE = (0.0, 7.0, 13.5), (27.0, 13.5, 5.4)       # crossovers at wetness 0.52 (slick/inter) and 0.80


def weather(laps, *, rain=0.0, persistence=0.8, wet_rates=(0.2,), dry_rate=0.04, start=(0.0,), margin=0.5,
            margin_sd=0.0, lgc=0.3, hazard_factor=1.0, forced=()):
    return WeatherConfig([rain] * laps, persistence, wet_rates, dry_rate, start, (SLICK, SLICK, SLICK, INTERMEDIATE, WET),
                         (-1, I_INTER, I_WET), BASE, SLOPE, margin, margin_sd, lgc, hazard_factor, tuple(forced))


def setup(n=6, laps=40, plans=None, wx=None, incidents=None, **kw):
    plans = plans or [CarPlan(1, 0, ((20, 2),)) for _ in range(n)]
    cfg = make_config(n=n, laps=laps, seed=3, plans=plans, **kw)
    tyres = TyreConfig(COMPOUNDS, [True, True, True, False, False], [[0.0, 0.4, 0.8, 0.0, 0.0]] * n,
                       [[0.08, 0.05, 0.03, 0.02, 0.02]] * n)
    return dataclasses.replace(cfg, tyres=tyres, weather=wx, incidents=incidents)


def stops(res, car):
    return [(e.lap, e.detail) for e in res.events if e.kind == "PIT_STOP" and e.car_index == car]


def test_a_dry_forecast_changes_nothing():
    laps = 40
    dry, wx = simulate_race(setup(laps=laps)), simulate_race(setup(laps=laps, wx=weather(laps)))
    raise_on_failure(wx)
    assert np.array_equal(dry.laps.lap_time_s, wx.laps.lap_time_s, equal_nan=True)
    assert [(e.lap, e.kind, e.car_index) for e in dry.events] == [(e.lap, e.kind, e.car_index) for e in wx.events]
    assert dry.wetness is None and np.all(wx.wetness == 0.0) and not wx.rain.any()


def test_rain_brings_intermediates_at_the_crossover_with_a_spread():
    n, laps = 8, 40
    res = simulate_race(setup(n=n, laps=laps, wx=weather(laps, forced=((10, 12),), margin=0.5, margin_sd=3.0)))
    raise_on_failure(res)
    w = res.wetness
    assert w[9] == 0.0 and w[10] == pytest.approx(0.2) and w[14] == 1.0            # 0.2 per rain lap from lap 10
    switch = [next(l for l, d in stops(res, i) if d.endswith("->INTERMEDIATE") or d.endswith("->WET")) for i in range(n)]
    assert min(switch) >= 11 and len(set(switch)) > 1                               # at the crossover, spread by margin
    assert all(res.laps.compound[i, switch[i]] in (I_INTER, I_WET) for i in range(n))
    kinds = [e.kind for e in res.events]
    assert "RAIN_START" in kinds and "RAIN_END" in kinds and "LOW_GRIP_ON" in kinds
    # the penalty is in the tyre_compound component: slicks at full wetness lose the slope
    car0 = res.attribution["tyre_compound"][0]
    lap = 14                                                                         # 0-based lap 14: wetness 1
    on = int(res.laps.compound[0, lap])
    assert car0[lap] == pytest.approx([0.0, 0.4, 0.8, 0.0, 0.0][on] + {0: 27.0, 3: 20.5, 4: 18.9}[on if on > 2 else 0])
    # a car that ran intermediates or wets is not held to the two-dry-specification rule (B6.3.6)
    assert DSQ not in res.classification.finish_status


def test_a_wet_start_dries_and_the_plan_resumes():
    n, laps = 6, 50
    res = simulate_race(setup(n=n, laps=laps, wx=weather(laps, start=(0.7,), dry_rate=0.04, margin=0.3)))
    raise_on_failure(res)
    for i in range(n):
        assert res.laps.compound[i, 0] == I_INTER and res.laps.tyre_age_laps[i, 0] == 0
        back = [l for l, d in stops(res, i) if d.startswith("INTERMEDIATE->")]
        assert len(back) == 1 and res.wetness[back[0]] < 0.52                       # back on slicks once dry enough
        assert res.laps.compound[i, back[0]] == 2                                   # the planned stop's compound, used up
        assert len(stops(res, i)) == 1                                              # the planned lap-20 stop waited
    assert "LOW_GRIP_OFF" in [e.kind for e in res.events]


def test_a_red_flag_in_the_wet_is_a_free_change():
    n, laps = 6, 40
    inc = IncidentConfig([0.0] * n, [0.0] * n, [0.0] * n, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, (3,), (2,), 1.4, 1.35, 1.2, 1.0,
                         0.25, 25.0, (("RED", 12, 1),))
    res = simulate_race(setup(n=n, laps=laps, incidents=inc,
                              wx=weather(laps, forced=((10, 3),), wet_rates=(0.25,), margin=5.0)))
    raise_on_failure(res)
    changes = [e for e in res.events if e.kind == "TYRE_CHANGE"]
    assert changes and all(e.lap == 12 for e in changes) and all(e.detail.endswith("under the red flag") for e in changes)
    assert all(res.laps.compound[e.car_index, 12] == I_INTER for e in changes)


def test_the_rain_chain_has_the_right_rate_and_persistence():
    laps, p, rho = 50, 0.2, 0.8
    cfg = setup(n=2, laps=laps, wx=weather(laps, rain=p, persistence=rho))
    rain = np.array([weather_path(dataclasses.replace(cfg, simulation_index=s),
                                  draw_random_inputs(dataclasses.replace(cfg, simulation_index=s)))[0] for s in range(300)])
    assert rain.mean() == pytest.approx(p, abs=0.02)
    stay = (rain[:, 1:] & rain[:, :-1]).sum() / rain[:, :-1].sum()
    assert stay == pytest.approx(p + rho * (1 - p), abs=0.03)


def test_wet_laps_raise_the_retirement_hazard():
    n, laps = 10, 30
    inc = IncidentConfig([0.01] * n, [0.0] * n, [0.0] * n, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, (3,), (2,), 1.4, 1.35, 1.2,
                         1.0, 0.25, 25.0)
    counts = {}
    for factor in (1.0, 3.0):
        wx = weather(laps, start=(1.0,), forced=((1, laps),), hazard_factor=factor, margin=0.5)
        counts[factor] = sum(sum(s == RETIRED for s in simulate_race(dataclasses.replace(
            setup(n=n, laps=laps, wx=wx, incidents=inc), simulation_index=k)).classification.finish_status) for k in range(40))
    assert counts[3.0] / counts[1.0] == pytest.approx(2.6, rel=0.3)    # 1 - (1 - 0.03)^29 over 1 - (1 - 0.01)^29


def test_weather_validation():
    with pytest.raises(ConfigError, match="dry compounds slicks"):
        dataclasses.replace(setup(laps=30), weather=dataclasses.replace(weather(30), family=(SLICK, SLICK, INTERMEDIATE, INTERMEDIATE, WET)))
    with pytest.raises(ConfigError, match="one value per lap"):
        setup(laps=30, wx=weather(10))
    with pytest.raises(ConfigError, match="no wet compound"):
        WeatherConfig([0.0] * 20, 0.5, (0.1,), 0.05, (0.0,), (SLICK, SLICK, SLICK, INTERMEDIATE, WET),
                              (-1, I_INTER, I_INTER), BASE, SLOPE, 0.5, 0.0, 0.3)


def test_assembled_weather_needs_wet_compounds(demo):
    from f1sim.config.layers import LayeredParameters
    from f1sim.experiments.assemble import build_race_config
    from f1sim.models.params import Layer, Origin, Param, Status
    from f1sim.models.template import StintSpec, StrategySpec  # noqa: F401  (the template keeps its plans)

    extra = {"weather.rain_prob": 0.1, "weather.persistence": 0.8, "weather.wet_rates": (0.1, 0.2), "weather.dry_rate": 0.04,
             "weather.start_wetness": (0.0,), "weather.switch_margin_s": 1.0, "weather.switch_margin_sd_s": 0.5,
             "weather.lgc_wetness": 0.3, "weather.hazard_factor": 2.0,
             **{f"weather.penalty_base_s.{f}": b for f, b in zip(("SLICK", "INTERMEDIATE", "WET"), BASE)},
             **{f"weather.penalty_slope_s.{f}": s for f, s in zip(("SLICK", "INTERMEDIATE", "WET"), SLOPE)}}
    params = tuple(Param(k, v, "-", Status.ASSUMED, Origin.DEFAULT, Layer.DEFAULT, "test") for k, v in extra.items())
    layers = LayeredParameters(demo.layers.defaults + params, demo.layers.estimated, demo.layers.overrides)
    with pytest.raises(ConfigError, match="INTERMEDIATE, WET"):
        build_race_config(demo.template, layers.resolve().to_engine_values(None), 1, 0)
    template = dataclasses.replace(demo.template, compounds=demo.template.compounds + ("INTERMEDIATE", "WET"),
                                   compound_is_dry=tuple(demo.template.compound_is_dry) + (False, False))
    tyre = tuple(Param(f"tyre.{c}.{k}", v, "s", Status.ASSUMED, Origin.DEFAULT, Layer.DEFAULT, "test")
                 for c in ("INTERMEDIATE", "WET") for k, v in (("offset_s", 0.0), ("deg_s_per_lap", 0.02)))
    layers = LayeredParameters(demo.layers.defaults + params + tyre, demo.layers.estimated, demo.layers.overrides)
    cfg = build_race_config(template, layers.resolve().to_engine_values(None), 1, 0)
    assert cfg.weather.family[-2:] == (INTERMEDIATE, WET) and cfg.weather.rain_prob.shape == (template.n_laps,)
    raise_on_failure(simulate_race(cfg))
