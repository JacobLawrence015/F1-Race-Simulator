"""Stage 6a: manual strategies, per-car policies and the comparison on common random numbers (D-056).
Every number here is invented test input, or the labelled synthetic demo."""
from __future__ import annotations

import dataclasses

import numpy as np
import pandas as pd
import pytest

from f1sim.engine.integrity import raise_on_failure
from f1sim.engine.race import simulate_race
from f1sim.errors import ConfigError
from f1sim.experiments.assemble import build_race_config
from f1sim.models.race import CarPlan, IncidentConfig, PolicyConfig
from f1sim.strategy import files as sf
from f1sim.strategy.evaluate import evaluate
from f1sim.strategy.report import render
from tests.conftest import make_config


def write(tmp_path, name, text):
    p = tmp_path / f"{name}.yaml"
    p.write_text(text, encoding="utf-8")
    return p


def test_stints_in_both_forms():
    assert sf.parse_stints("MEDIUM@28,HARD") == (("MEDIUM", 28), ("HARD", None))
    assert sf.parse_stints([{"compound": "medium", "laps": 20}, {"compound": "HARD", "end_lap": 45},
                            {"compound": "MEDIUM"}]) == (("MEDIUM", 20), ("HARD", 45), ("MEDIUM", None))
    for bad in ("MEDIUM,HARD", "MEDIUM@20,HARD@30", [{"compound": "SOFT"}, {"compound": "HARD"}]):
        with pytest.raises(ConfigError):
            sf.parse_stints(bad)


def test_load_and_validate_against_the_race(demo, tmp_path):
    t = demo.template
    good = sf.load_strategy(write(tmp_path, "good", "name: ok\ncars:\n  leclerc:\n    stints: MEDIUM@30,HARD\n"
                                  "    energy: [neutral, attack]\n    pace_mode: push\n"))
    v = sf.validate(good, t, dry_specs_required=2)
    assert v.ok and any("not modelled" in w for w in v.warnings) and any("not checked" in w for w in v.warnings)
    bad = sf.load_strategy(write(tmp_path, "bad", """name: bad
event: 2026-99-elsewhere
cars:
  leclerc:
    stints: MEDIUM@70,MEDIUM
    energy: [attack]
  hamilton:
    stints: HYPERSOFT@20,HARD
    contingency: {late_compound: WET}
  nobody:
    stints: SOFT@10,HARD
"""))
    errors = " | ".join(sf.validate(bad, t, dry_specs_required=2).errors)
    for text in ("not 2026-00-synthetic", "stops must be on laps 1 to 61", "TYR-05", "energy mode",
                 "HYPERSOFT is not available", "need min_stint_laps", "late_compound WET", "'nobody' is not a car"):
        assert text in errors, text
    with pytest.raises(ConfigError, match="unknown field"):
        sf.load_strategy(write(tmp_path, "typo", "name: x\ncars:\n  leclerc:\n    stint: MEDIUM@30,HARD\n"))


def test_tyre_sets_are_checked_when_imported(demo, tmp_path):
    class View:
        def table(self, name, **_):
            return pd.DataFrame({"driver_id": ["leclerc"] * 3, "compound_role": ["MEDIUM", "HARD", "SOFT"],
                                 "new": [True, True, False]})

    st = sf.load_strategy(write(tmp_path, "s", "name: s\ncars:\n  leclerc:\n    stints: MEDIUM@20,HARD@40,HARD\n"))
    errors = sf.validate(st, demo.template, dry_specs_required=2, view=View()).errors
    assert errors == ("ferrari:leclerc: needs 2 new HARD set(s), 1 available",)


def test_applying_a_strategy_fixes_the_cars_plan(demo, tmp_path):
    st = sf.load_strategy(write(tmp_path, "s", """name: mine
cars:
  hamilton:
    stints: SOFT@15,HARD
    energy: [attack, neutral]
    contingency: {min_stint_laps: 6, safety_car_min_stint_laps: 6, late_compound: soft}
"""))
    t, layers = sf.apply_to(st, demo.template, demo.layers)
    k = t.car_ids.index("ferrari:hamilton")
    assert [(s.compound, s.end_lap) for s in t.strategies[k].stints] == [("SOFT", 15), ("HARD", None)]
    assert t.strategies[k].strategy_id == "strategy:mine"
    assert t.strategies[: k] == demo.template.strategies[: k]
    values = layers.resolve().to_engine_values(None)
    cfg = build_race_config(t, values, 3, 0)
    assert cfg.plans[k].stops == ((15, t.compounds.index("HARD")),) and cfg.plans[k].energy_modes == (1, 0)
    assert cfg.car_policies[k].sc_min_stint_laps == 6 and cfg.car_policies[k].late_compound == t.compounds.index("SOFT")
    assert sum(p is not None for p in cfg.car_policies) == 1 and cfg.policy is None
    src = layers.resolve().get(f"policy.car.ferrari:hamilton.min_stint_laps").source
    assert src.startswith("strategy:mine (s.yaml, sha256 ")


def test_a_fixed_car_keeps_its_plan_when_the_others_draw(demo, tmp_path):
    from f1sim.config.layers import LayeredParameters
    from f1sim.models.params import Layer, Origin, Param, Status

    menu = tuple(Param(n, v, "-", Status.ASSUMED, Origin.DEFAULT, Layer.DEFAULT, "test") for n, v in
                 (("strategy.menu", ("MEDIUM@10,HARD", "HARD@40,MEDIUM")), ("strategy.menu_weight", (0.5, 0.5))))
    base = LayeredParameters(demo.layers.defaults + menu, demo.layers.estimated, demo.layers.overrides)
    st = sf.load_strategy(write(tmp_path, "s", "name: s\ncars:\n  leclerc:\n    stints: SOFT@20,MEDIUM\n"))
    t, layers = sf.apply_to(st, demo.template, base)
    k = t.car_ids.index("ferrari:leclerc")
    for sim in range(5):
        plan = build_race_config(t, layers.resolve().to_engine_values(None), 4, sim).plans[k]
        assert plan.stops == ((20, t.compounds.index("MEDIUM")),)


def test_a_cars_own_policy_applies_to_that_car_only():
    n, laps = 4, 40
    plans = [CarPlan(1, 0, ((25, 2),)) for _ in range(n)]
    inc = IncidentConfig([0.0] * n, [0.0] * n, [0.0] * n, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, (4,), (2,), 1.4, 1.35, 1.2,
                         1.0, 0.25, 25.0, (("SC", 15, 4),))
    cfg = dataclasses.replace(make_config(n=n, laps=laps, seed=2, plans=plans), incidents=inc,
                              car_policies=(PolicyConfig(sc_min_stint_laps=8, min_stint_laps=8), None, None, None))
    res = simulate_race(cfg)
    raise_on_failure(res)
    stops = {i: [e.lap for e in res.events if e.kind == "PIT_STOP" and e.car_index == i] for i in range(n)}
    assert stops[0] == [15] and all(stops[i] == [25] for i in (1, 2, 3))
    with pytest.raises(ConfigError, match="one entry"):
        dataclasses.replace(cfg, car_policies=(None,))


def test_evaluation_on_common_random_numbers(demo, tmp_path):
    a = sf.load_strategy(write(tmp_path, "a", "name: a\ncars:\n  leclerc:\n    stints: MEDIUM@30,HARD\n"))
    same = dataclasses.replace(a, name="same")
    b = sf.load_strategy(write(tmp_path, "b", "name: b\ncars:\n  leclerc:\n    stints: SOFT@12,MEDIUM@36,HARD\n"))
    ev = evaluate(demo.template, demo.layers, [a, same, b], n_simulations=30, master_seed=8)
    assert ev.names == ("a", "same", "b") and ev.car_ids == ("ferrari:leclerc", "ferrari:hamilton")
    assert np.array_equal(ev.data[0], ev.data[1], equal_nan=True)                 # same plan, same numbers
    d = ev.paired(1)["team points"]
    assert d.value == 0.0 and not d.excludes_zero
    assert ev.explanation(2)["ferrari:leclerc"]["stops"] == pytest.approx(2.0)
    assert ev.variance_reduction(2) > 1.0
    o = ev.objectives(0)
    assert 0 <= o["ferrari:leclerc"]["P(win)"].value <= 1 and "expected constructors' points" in o["team"]
    again = evaluate(demo.template, demo.layers, [a, b], n_simulations=30, master_seed=8, workers=2)
    assert np.array_equal(again.data[1], ev.data[2], equal_nan=True)              # workers do not matter
    text = render(ev, {"event": "demo"})
    assert "Against the reference (a)" in text and "variance reduction" in text and "| b | ferrari:leclerc | 2.00 |" in text


def test_create_and_show_from_the_cli(tmp_path, capsys):
    from f1sim.cli.main import main

    out = tmp_path / "x.yaml"
    assert main(["strategy", "create", "--name", "x", "--car", "leclerc=MEDIUM@28,HARD", "--car",
                 "hamilton=HARD@30,MEDIUM", "--out", str(out)]) == 0
    assert main(["strategy", "show", str(out)]) == 0
    printed = capsys.readouterr().out
    assert "leclerc: MEDIUM@28,HARD" in printed and "hamilton: HARD@30,MEDIUM" in printed
    assert main(["strategy", "create", "--name", "x", "--car", "leclerc=MEDIUM", "--out", str(out)]) != 0
