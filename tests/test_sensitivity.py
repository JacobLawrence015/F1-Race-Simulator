"""Stage 8a: the sensitivity analysis moves one thing at a time, on the same random numbers (D-063). Synthetic demo only."""
from __future__ import annotations

import dataclasses

import numpy as np
import pandas as pd
import pytest

from f1sim.cli.main import main
from f1sim.demo import BANNER
from f1sim.errors import ConfigError
from f1sim.models.params import Status, Uncertainty
from f1sim.validation import sensitivity as sn


@pytest.fixture(scope="module")
def race(demo):
    """The demo with its synthetic parameters labelled as estimated, so that there is something to move."""
    est = tuple(dataclasses.replace(p, status=Status.ESTIMATED) if p.status == Status.SYNTHETIC else p for p in demo.layers.estimated)
    dfl = tuple(dataclasses.replace(p, status=Status.ESTIMATED) if p.status == Status.SYNTHETIC else p for p in demo.layers.defaults)
    return demo.template, dataclasses.replace(demo.layers, estimated=est, defaults=dfl)


def by_label(knobs):
    return {k.label: k for k in knobs}


def test_knobs_cover_every_estimate_once(race):
    template, layers = race
    knobs, skipped = sn.find_knobs(template, layers, sn.load_steps())
    moved = [p.name for k in knobs for p in (k.up or k.down)]
    want = {p.name for p in layers.resolve() if p.status in (Status.ESTIMATED, Status.ASSUMED) and not p.is_missing}
    assert len(moved) == len(set(moved)) and set(moved) | set(skipped) == want and not set(moved) & set(skipped)
    k = by_label(knobs)
    teams = {e.team_id for e in template.entries}
    assert {f"pace.car_offset_s.{t}" for t in teams} <= set(k)                                            # every team's car by itself
    mine = [template.entries[i].driver_id for i in template.primary_car_indices()]
    assert all(f"pace.driver_offset_s.{d}" in k for d in mine)
    rest = k[f"pace.driver_offset_s: the other {len(template.entries) - 2} drivers"]
    assert len(rest.up) == len(template.entries) - 2 and not any(p.name.endswith(d) for p in rest.up for d in mine)


def test_steps(race):
    template, layers = race
    params = layers.resolve()
    k = by_label(sn.find_knobs(template, layers, sn.load_steps())[0])
    for knob in k.values():
        for p, sign in [(p, -1) for p in knob.down] + [(p, 1) for p in knob.up]:
            old = params.get(p.name)
            a, b = np.atleast_1d(np.array(old.value, dtype=float)), np.atleast_1d(np.array(p.value, dtype=float))
            assert (np.sign(b - a) * np.sign(np.where(a == 0, 1, a)) * sign >= 0).all() or old.uncertainty or "offset" in p.name, p.name
            assert p.uncertainty == old.uncertainty and p.units == old.units and type(p.value) is type(old.value)
            if old.uncertainty:
                assert knob.stated and abs(p.value - old.value) == pytest.approx(old.uncertainty.sd)
            if p.units == "probability":
                assert 0 <= p.value <= 1
    assert k["overtake.pass_bonus"].down == () and k["overtake.pass_bonus"].up[0].value == 0.1             # a probability cannot fall below 0
    t = [p for p in layers.estimated if p.name.startswith("pace.car_offset_s.")][0]
    heavy = dataclasses.replace(layers, estimated=tuple(dataclasses.replace(p, uncertainty=Uncertainty("t4", sd=0.2)) if p is t else p for p in layers.estimated))
    up = by_label(sn.find_knobs(template, heavy, sn.load_steps())[0])[t.name].up[0]
    assert up.value - t.value == pytest.approx(0.2 * 1.1416, rel=1e-3)                                      # the t4 deviate where a normal has 1


def test_effects_are_paired_signed_and_independent_of_workers(race, demo):
    kw = dict(n_simulations=24, master_seed=5, confidence=0.95)
    mine = template_team(race[0])
    one = sn.analyse([race], sn.load_steps(), workers=1, only="pace.car_offset_s", **kw)
    two = sn.analyse([race], sn.load_steps(), workers=2, only="pace.car_offset_s", **kw)
    assert np.array_equal(one.data, two.data, equal_nan=True)
    t = one.table().set_index("parameter")
    own = t.loc[f"pace.car_offset_s.{mine}"]
    assert own["down"] > 0 > own["up"] and own["down_place"] < 0 < own["up_place"] and own["matters"]      # a faster car scores more
    assert t["largest"].tolist() == sorted(t["largest"], reverse=True)
    k = [x.label for x in one.knobs].index(f"pace.car_offset_s.{mine}")
    d = one.data[2 + 2 * k, 0, ..., 0].sum(axis=1) - one.data[0, 0, ..., 0].sum(axis=1)
    assert own["up"] == pytest.approx(d.mean()) and own["up_races"] == np.count_nonzero(d)
    gain = sn.analyse([race, race], sn.load_steps(), workers=1, only="pace.car_offset_s.", **{**kw, "n_simulations": 6})
    assert (gain.outcome(0) == 0).all() and gain.table()["largest"].max() == 0                               # a plan gains nothing over itself


def template_team(template):
    return template.entries[template.primary_car_indices()[0]].team_id


def test_a_parameter_the_race_does_not_use_has_no_effect(race):
    r = sn.analyse([race], sn.load_steps(), n_simulations=6, master_seed=1, workers=1, confidence=0.95, only="energy.attack")
    t = r.table()
    assert len(t) == 2 and (t[["down_races", "up_races"]] == 0).all(axis=None) and not t["matters"].any()


def test_bad_steps_and_empty_choices(race, tmp_path):
    f = tmp_path / "s.yaml"
    for text in ("steps: {}", "default_relative: {estimated: 0.2, assumed: 0.5}\nsteps: {a: {relative: 0}}\nskip: {}",
                 "default_relative: {estimated: 0.2, assumed: 0.5}\nsteps: {a: {relative: 1, absolute: 1, why: x}}\nskip: {}"):
        f.write_text(text, encoding="utf-8")
        with pytest.raises(ConfigError, match="malformed"):
            sn.load_steps(f)
    with pytest.raises(ConfigError, match="no parameter to move"):
        sn.analyse([race], sn.load_steps(), n_simulations=4, master_seed=1, workers=1, confidence=0.95, only="nothing-like-this")


def test_command(tmp_path, capsys):
    where = [str(tmp_path / n) for n in ("s.md", "s.csv", "s.png")]
    assert main(["sensitivity", "--demo", "-n", "6", "--seed", "2", "--workers", "1", "--only", "overtake", "--out", where[0], "--csv", where[1], "--plot", where[2]]) == 0
    text = (tmp_path / "s.md").read_text(encoding="utf-8")
    assert BANNER in text and "Which estimates matter" in text and "`overtake.pass_bonus`" in text
    assert "overtake.pass_bonus" in set(pd.read_csv(where[1])["parameter"]) and (tmp_path / "s.png").stat().st_size > 10_000
    capsys.readouterr()
    assert main(["sensitivity", "--demo", "--plot", "x.pdf"]) == 2 and "--plot writes" in capsys.readouterr().err
    assert main(["sensitivity", "--event", "2026-19-rodriguez", "--strategy", "f.yaml", "--model", "v5b"]) == 2


def test_command_with_a_strategy(tmp_path, capsys):
    f = tmp_path / "mine.yaml"
    f.write_text("name: long-first\ncars:\n  leclerc:\n    stints: MEDIUM@35,HARD\n  hamilton:\n    stints: MEDIUM@35,HARD\n", encoding="utf-8")
    assert main(["sensitivity", "--demo", "--strategy", str(f), "-n", "6", "--seed", "2", "--workers", "1", "--only", "overtake"]) == 0
    text = capsys.readouterr().out
    assert "points long-first gains over the model's plan" in text and "Places if lower" not in text
