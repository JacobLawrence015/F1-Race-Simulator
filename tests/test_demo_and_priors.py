"""The synthetic demo dataset (brief rule 2) and the user-supplied overtaking priors (P-003)."""
from __future__ import annotations

import runpy
from pathlib import Path

import yaml

from f1sim.config.layers import read_yaml
from f1sim.demo import BANNER, DEMO_PATH
from f1sim.demo.build import build_demo_dataset, render_yaml
from f1sim.models.params import Layer, Origin, Status

ROOT = Path(__file__).resolve().parent.parent
PRIORS = ROOT / "f1sim" / "config" / "priors" / "overtaking_user_supplied.yaml"


def test_committed_demo_file_equals_the_generator_output():
    assert DEMO_PATH.read_text(encoding="utf-8").replace("\r\n", "\n") == render_yaml(build_demo_dataset())


def test_every_demo_parameter_is_labelled_synthetic(demo):
    assert demo.template.synthetic
    assert all(p.status == Status.SYNTHETIC and p.origin == Origin.SYNTHETIC for p in demo.layers.estimated)
    assert all(p.layer == Layer.DEFAULT for p in demo.layers.defaults)
    raw = read_yaml(DEMO_PATH)
    assert raw["meta"]["status"] == "synthetic" and raw["meta"]["banner"] == BANNER
    assert DEMO_PATH.read_text(encoding="utf-8").startswith(f"# {BANNER}")


def test_grid_size_comes_from_the_data_not_the_code(demo):
    raw = read_yaml(DEMO_PATH)
    assert len(demo.template.entries) == len(raw["entries"])
    teams = {e.team_id for e in demo.template.entries}
    assert len(teams) == len({e["team_id"] for e in raw["entries"]})
    assert demo.template.primary_driver_ids == ("leclerc", "hamilton")


def test_demo_laps_follow_the_regulation_distance(demo):
    regs = demo.regulations.params
    lap = demo.layers.resolve().get("circuit.lap_length_m").value
    laps = demo.template.n_laps
    assert laps * lap > regs["reg.race_distance_min"].value >= (laps - 1) * lap


def test_primary_team_sits_at_the_field_median_in_the_demo(demo):
    params = demo.layers.resolve()
    offsets = sorted((params.get(f"pace.car_offset_s.{t}").value, t) for t in {e.team_id for e in demo.template.entries})
    assert offsets[(len(offsets) - 1) // 2][1] == demo.template.primary_team_id


def test_overtaking_priors_match_the_users_file_exactly():
    source = runpy.run_path(str(ROOT / "legacy" / "tracks.py"))["track_parameters"]
    priors = yaml.safe_load(PRIORS.read_text(encoding="utf-8"))
    assert priors["origin"] == "user_supplied" and priors["status"] == "assumed"
    rows = {r["name_in_source"]: r for r in priors["circuits"]}
    assert set(rows) == set(source)
    for name, values in source.items():
        r = rows[name]
        assert (r["threshold_s"], r["steepness_per_s"], r["maximum_chance"]) == \
               (values["threshold"], values["steepness"], values["maximum_chance"]), name
    ids = [r["circuit_id"] for r in priors["circuits"]]
    assert len(ids) == len(set(ids)) == 22
    assert "sepang" not in ids and priors["not_covered"] == ["sepang"]
    assert all(0 < r["maximum_chance"] <= 1 for r in priors["circuits"])
