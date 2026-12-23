"""Stage 8a: the Student-t pace errors and the three declared variants (D-062). Every number here is invented."""
from __future__ import annotations

import dataclasses
from types import SimpleNamespace

import numpy as np
import pytest
from scipy import stats

from f1sim.config.layers import LayeredParameters
from f1sim.errors import ConfigError
from f1sim.estimation import v1, v7
from f1sim.models.params import Layer, Origin, Param, ResolvedParameterSet, Status, Uncertainty, t4_deviate
from tests.test_season_profiles import _race


def _pace(name, value, sd):
    return Param(name, value, "s", Status.ESTIMATED, Origin.DERIVED, Layer.ESTIMATED, "test", uncertainty=Uncertainty("normal", sd=sd),
                 evidence="qualifying gap; sd from 3 walk-forward team errors")


def test_t4_deviate_is_the_student_t_at_the_same_probability():
    z = np.linspace(-7, 7, 141)
    got = np.array([t4_deviate(float(x)) for x in z])
    left = z <= 0                                                       # the upper tail follows by symmetry, without rounding
    assert got[left] == pytest.approx(stats.t.ppf(stats.norm.cdf(z[left]), 4), rel=1e-9, abs=1e-9)
    assert got == pytest.approx(-got[::-1], rel=1e-12, abs=1e-12) and (np.diff(got) > 0).all() and t4_deviate(0.0) == 0.0


def test_only_a_t4_parameter_changes_its_draw():
    a, b = _pace("a", 1.0, 0.5), dataclasses.replace(_pace("b", 1.0, 0.5), uncertainty=Uncertainty("t4", sd=0.5))
    params = ResolvedParameterSet.from_params([a, b])
    values = params.to_engine_values({"a": 2.0, "b": 2.0})
    assert values["a"] == 2.0 and values["b"] == 1.0 + 0.5 * t4_deviate(2.0)
    assert params.to_engine_values(None)["b"] == 1.0
    with pytest.raises(ConfigError, match="t4 uncertainty needs a finite sd"):
        Uncertainty("t4", sd=-1.0)


def test_scales_recover_what_was_planted_and_resist_outliers():
    rng = np.random.default_rng(4)
    t = 0.003 * rng.standard_t(4, 20000)
    assert v7.t_scale(t, 0.01, 0) == pytest.approx(0.003, rel=0.03)
    clean = 0.004 * rng.standard_normal(180)
    dirty = np.concatenate([clean, [0.05, -0.06, 0.05, 0.07]])
    rms = lambda x: float(np.sqrt(np.mean(x * x)))  # noqa: E731
    assert rms(dirty) > 2 * rms(clean)
    for f in (v7.t_scale, v7.robust_sd):
        assert f(dirty, 0.004, 22) == pytest.approx(f(clean, 0.004, 22), rel=0.08)
    assert v7.robust_sd(clean, 0.004, 0) == pytest.approx(0.004, rel=0.15)
    assert v7.t_scale(np.array([]), 0.002, 22) == pytest.approx(0.002) and v7.robust_sd(np.array([]), 0.002, 22) == pytest.approx(0.002)


def _history():
    """Invented races: fitted race pace and a qualifying lap for every driver, with one race far off."""
    rng = np.random.default_rng(2)
    out = []
    for i in range(5):
        f = _race(i + 1, {})
        off = 1.5 if i == 3 else 0.15
        f.quali_best.update({d: 88.0 + 0.1 * k + rng.normal(0, off) for k, d in enumerate("abcdef")})
        out.append(f)
    return out


def test_errors_are_those_v1_uses():
    """The same walk-forward errors, pooled v1's way, give v1's sd: only the distribution differs."""
    h, pt, pd = _history(), (0.0017, 22), (0.0011, 22)
    e = v7.pace_errors(h)
    sd_t, sd_d, n_t, n_d = v1.pace_sd(h, pt, pd)
    pooled = lambda x, p: float(np.sqrt((np.sum(x * x) + p[1] * p[0] ** 2) / (len(x) + p[1])))  # noqa: E731
    assert (len(e.team), len(e.driver)) == (n_t, n_d) == (15, 30)
    assert pooled(e.team, pt) == pytest.approx(sd_t) and pooled(e.driver, pd) == pytest.approx(sd_d)
    assert e.team_front.sum() == 10 and e.driver_front.sum() == 20              # two of three teams: the middle one is in the faster half


@dataclasses.dataclass(frozen=True)
class _Base:
    layers: LayeredParameters
    template: object
    prediction: object
    notes: tuple


@pytest.mark.parametrize("variant, kind, scales", [("v7", "t4", 1), ("v7b", "t4", 2), ("v7c", "normal", 1)])
def test_variants_change_only_the_spread(variant, kind, scales):
    params = [_pace(f"pace.car_offset_s.{t}", x, 0.4) for t, x in (("t1", -0.3), ("t2", 0.0), ("t3", 0.4))]
    params += [_pace(f"pace.driver_offset_s.{d}", 0.0, 0.3) for d in "abcdef"] + [_pace("pace.other", 1.0, 0.7)]
    team = {"a": "t1", "b": "t1", "c": "t2", "d": "t2", "e": "t3", "f": "t3"}
    base = _Base(LayeredParameters((), tuple(params)), SimpleNamespace(entries=[SimpleNamespace(driver_id=d, team_id=t) for d, t in team.items()]),
                 SimpleNamespace(ref_lap0_s=90.0), ("kept",))
    out = v7.with_pace_errors(base, _history(), config_v1=v1.load_v1_config(), config=v7.load_v7_config(), variant=variant)
    new = {p.name: p for p in out.layers.estimated}
    assert [(p.name, p.value, p.status) for p in params] == [(p.name, p.value, p.status) for p in out.layers.estimated]
    assert new["pace.other"] == params[-1] and out.notes[0] == "kept" and variant in out.notes[1]
    cars = [new[f"pace.car_offset_s.{t}"].uncertainty for t in ("t1", "t2", "t3")]
    assert {u.kind for u in cars} == {kind} and len({u.sd for u in cars}) == scales and cars[0] == cars[1]
    assert new["pace.driver_offset_s.a"].uncertainty == new["pace.driver_offset_s.d"].uncertainty
    assert "3 walk-forward team errors" not in new["pace.car_offset_s.t1"].evidence and "15 walk-forward errors" in new["pace.car_offset_s.t1"].evidence
    with pytest.raises(ConfigError, match="unknown model v7 variant"):
        v7.with_pace_errors(base, [], config_v1=v1.load_v1_config(), config=v7.load_v7_config(), variant="v7z")


def test_the_strategy_races_use_the_current_model_and_stored_runs_keep_their_own(demo):
    """D-064. v7d is v7b's spread on v5; a run stored with v5b and v5 is rebuilt with v5b and v5."""
    from f1sim.estimation.models import CURRENT_MODEL, MODELS
    from f1sim.estimation.v3 import load_v3_config
    from f1sim.strategy.environment import MODEL_OF, build_environments

    assert v7.BASE == {"v7": "v5b", "v7b": "v5b", "v7c": "v5b", "v7d": "v5"} and set(v7.BASE) == set(v7.VARIANTS)
    assert v7.VARIANTS["v7d"] == v7.VARIANTS["v7b"] and MODEL_OF["lap_time"] == CURRENT_MODEL == "v7b" and set(MODEL_OF.values()) <= set(MODELS)
    built = []
    builder = SimpleNamespace(cfg3=load_v3_config(), build=lambda model, event: built.append(model) or SimpleNamespace(template=demo.template, layers=demo.layers))
    now = build_environments(builder, "x")
    assert built == ["v5c", "v7b", "v7d"] and {k: e.model for k, e in now.items()} == MODEL_OF
    built.clear()
    old = build_environments(builder, "x", ("plan_choice",), {"lap_time": "v5b", "plan_choice": "v5"})
    assert built == ["v5c", "v5"] and old["plan_choice"].model == "v5"
