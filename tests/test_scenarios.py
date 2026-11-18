"""Stage 5d: scenario profiles, and weather from the notices before the start (D-055). Invented test input."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from f1sim.config.layers import LayeredParameters
from f1sim.errors import ConfigError
from f1sim.estimation import weather as wt
from f1sim.experiments.scenarios import apply_scenario, load_scenario
from f1sim.models.params import Layer, Origin, Param, Status, Uncertainty


def _p(name, value, units, layer=Layer.ESTIMATED, sd=None):
    return Param(name, value, units, Status.ESTIMATED, Origin.DERIVED, layer, "test",
                 uncertainty=Uncertainty("normal", sd=sd) if sd is not None else None)


def _layers(overrides=()):
    est = (_p("incident.hazard_per_lap.ferrari", 0.002, "probability", sd=0.0005), _p("incident.lap1_hazard", 0.01, "probability"),
           _p("incident.rate_per_race.SC", 0.6, "per race"), _p("incident.rate_per_race.VSC", 0.4, "per race"),
           _p("weather.rain_prob", 0.6, "probability"), _p("weather.start_wetness", (0.5, 0.8), "wetness"),
           _p("pace.reference_lap_s", 90.0, "s"))
    return LayeredParameters((), est, tuple(overrides))


def test_built_in_scenarios_load():
    for name in ("clean", "normal", "high-risk", "high_risk"):
        sc = load_scenario(name)
        assert sc.built_in and sc.evidence and len(sc.sha256) == 64
    with pytest.raises(ConfigError, match="unknown scenario"):
        load_scenario("stormy")


def test_high_risk_scales_values_and_their_uncertainty():
    layers, changed = apply_scenario(_layers(), load_scenario("high_risk"))
    v = layers.resolve()
    assert changed == ["incident.hazard_per_lap.ferrari", "incident.lap1_hazard", "incident.rate_per_race.SC",
                       "incident.rate_per_race.VSC", "weather.rain_prob"]
    hz = v.get("incident.hazard_per_lap.ferrari")
    assert hz.value == pytest.approx(0.0033) and hz.uncertainty.sd == pytest.approx(0.000825) and hz.layer == Layer.OVERRIDE
    assert hz.source.startswith("scenario:high_risk (high_risk.yaml, sha256 ") and "x 1.65" in hz.transformations[-1]
    assert v.get("incident.rate_per_race.SC").value == pytest.approx(1.23)
    assert v.get("weather.rain_prob").value == 1.0                     # a probability is capped at 1
    assert v.get("pace.reference_lap_s").value == 90.0


def test_clean_switches_risks_off_and_your_overrides_win():
    mine = Param("incident.rate_per_race.SC", 0.9, "per race", Status.USER_OVERRIDE, Origin.USER_SUPPLIED, Layer.OVERRIDE, "you")
    layers, changed = apply_scenario(_layers((mine,)), load_scenario("clean"))
    v = layers.resolve()
    assert v.get("incident.hazard_per_lap.ferrari").value == 0.0 and v.get("weather.start_wetness").value == (0.0, 0.0)
    assert v.get("incident.rate_per_race.SC").value == 0.9 and "incident.rate_per_race.SC" not in changed
    assert v.get("incident.rate_per_race.VSC").value == 0.0
    assert apply_scenario(_layers(), load_scenario("normal"))[1] == []


def test_a_custom_scenario_file(tmp_path):
    f = tmp_path / "mine.yaml"
    f.write_text("name: wet_weekend\ndescription: rain likely\nevidence: my forecast\nscale: {}\n"
                 "set:\n  weather.rain_prob: 0.05\n  weather.start_wetness: [0.7]\n", encoding="utf-8")
    sc = load_scenario(str(f))
    layers, changed = apply_scenario(_layers(), sc)
    v = layers.resolve()
    assert not sc.built_in and changed == ["weather.rain_prob", "weather.start_wetness"]
    assert v.get("weather.rain_prob").value == 0.05 and v.get("weather.start_wetness").value == (0.7,)
    assert v.get("weather.rain_prob").status == Status.USER_OVERRIDE
    bad = tmp_path / "bad.yaml"
    bad.write_text("name: x\nscale: {a: -1}\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="malformed"):
        load_scenario(str(bad))


# --- weather from the notices before the start ---------------------------------------------------------

def test_lap_rain_probability_inverts_the_race_risk():
    for risk, laps, rho in ((0.3, 50, 0.85), (0.9, 70, 0.85), (0.5, 60, 0.0)):
        p = wt.lap_rain_prob(risk, laps, rho)
        assert 1 - (1 - p) * (1 - p * (1 - rho)) ** (laps - 1) == pytest.approx(risk, abs=1e-9)
    assert wt.lap_rain_prob(0.0, 50, 0.85) == 0.0
    assert wt.lap_rain_prob(1.0, 50, 0.85) == pytest.approx(wt.lap_rain_prob(0.99, 50, 0.85))


CS = wt.ChainSettings(0.85, (0.03, 0.08, 0.15, 0.25), 0.035, 0.3, draws=2000)


def test_event_probability_rises_with_the_risk():
    rng = np.random.default_rng(1)
    u, pick = rng.random((2000, 60)), rng.random(2000)
    probs = [wt.event_probability(r, 60, CS, u, pick) for r in (0.0, 0.2, 0.5, 0.9)]
    assert probs[0] == 0.0 and all(a < b for a, b in zip(probs[:-1], probs[1:]))
    assert probs[-1] < 0.9                      # drizzle never makes the track wet


def test_the_rain_scale_follows_what_happened():
    dry = [wt.WeatherFacts(f"e{i}", 60, 0.5, False, False) for i in range(10)]
    wet = [wt.WeatherFacts(f"e{i}", 60, 0.5, False, True) for i in range(10)]
    assert wt.fit_rain_scale([], CS, 0.7) == (1.0, 0, 0, 0.0)
    s_dry, n, k, total = wt.fit_rain_scale(dry, CS, 0.7)
    assert s_dry < 0.6 and (n, k, total) == (10, 0, 5.0)
    assert wt.fit_rain_scale(wet, CS, 0.7)[0] > 1.3
    no_risk = [wt.WeatherFacts("x", 60, None, False, True)]
    assert wt.fit_rain_scale(no_risk, CS, 0.7) == (1.0, 0, 0, 0.0)


class _View:
    def __init__(self, notices=None, tables=None):
        self.notices, self.tables = notices, tables or {}

    def pre_start_notices(self, event_id):
        return self.notices.copy()

    def table(self, name, **_):
        return self.tables[name].copy()


def _notices(rows):
    t0 = pd.Timestamp("2026-05-01T12:00:00Z")
    return pd.DataFrame([{"time": t0 + pd.Timedelta(minutes=i), "sequence": i, "kind": k, "message": m}
                         for i, (k, m) in enumerate(rows)], columns=["time", "sequence", "kind", "message"])


def test_prestart_notices_give_the_risk_and_the_grip():
    v = _View(_notices([("RAIN_RISK", "RISK OF RAIN FOR THE F1 RACE IS 20%"), ("LOW_GRIP_ON", "LOW GRIP CONDITIONS"),
                        ("RAIN_RISK", "RISK OF RAIN FOR THE F1 RACE IS 40%"), ("OTHER", "DRS ENABLED")]))
    assert wt.prestart_weather(v, "e") == wt.PreStartWeather(0.4, True, 4)
    v = _View(_notices([("LOW_GRIP_ON", "LOW GRIP CONDITIONS"), ("LOW_GRIP_OFF", "NORMAL GRIP CONDITIONS")]))
    assert wt.prestart_weather(v, "e") == wt.PreStartWeather(None, False, 2)


def test_weather_facts_find_tyre_changing_rain():
    notices = _notices([("RAIN_RISK", "RISK OF RAIN FOR THE F1 RACE IS 80%")])
    res = pd.DataFrame({"driver_id": list("abcd"), "laps_completed": [50] * 4})
    rc = pd.DataFrame({"kind": ["OTHER"], "lap_number": [10]})

    def stints(switch_laps):
        rows = [{"driver_id": d, "stint_number": 1, "compound_role": "MEDIUM", "lap_start": 1} for d in "abcd"]
        rows += [{"driver_id": d, "stint_number": 2, "compound_role": "INTERMEDIATE", "lap_start": l}
                 for d, l in zip("abcd", switch_laps)]
        return pd.DataFrame(rows)

    facts = wt.weather_facts(_View(notices, {"results": res, "race_control": rc, "stints": stints([30, 31, 31])}), "e")
    assert facts == wt.WeatherFacts("e", 50, 0.8, False, True)
    assert not wt.weather_facts(_View(notices, {"results": res, "race_control": rc, "stints": stints([2, 2, 30])}), "e").rain_in_race
    lgc = pd.DataFrame({"kind": ["LOW_GRIP_ON"], "lap_number": [40]})
    assert wt.weather_facts(_View(notices, {"results": res, "race_control": lgc, "stints": stints([])}), "e").rain_in_race


def test_v6_config_and_variants():
    from f1sim.estimation.v6 import VARIANTS, load_v6_config

    cfg = load_v6_config()
    assert set(VARIANTS) == {"v6", "v6b", "v6c"} and cfg.chain.persistence == 0.85 and cfg.chain.wet_rates[0] == 0.03
