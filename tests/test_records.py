"""Stage 7a: stored optimiser runs, the races they name, and what the command line works on (D-058).
The labelled synthetic demo, as a strategy environment."""
from __future__ import annotations

import argparse
import dataclasses
from datetime import datetime, timezone

import numpy as np
import pandas as pd
import pytest

from f1sim.cli.inputs import add_arguments, load_inputs, on_strategy_race
from f1sim.cli.main import main
from f1sim.engine.race import simulate_race
from f1sim.errors import ConfigError, IntegrityError
from f1sim.experiments.assemble import build_race_config
from f1sim.models.params import Layer, Status
from f1sim.models.race import result_hash
from f1sim.models.seeding import parameter_deviates
from f1sim.strategy import optimiser as op
from f1sim.strategy import records
from f1sim.strategy.environment import REFERENCE
from f1sim.strategy.files import CarStrategy, Strategy
from f1sim.strategy.pool import candidate_of, configure, plan_of
from tests.test_optimiser import SMALL, env  # noqa: F401  (the demo as a strategy environment)

CREATED = datetime(2026, 12, 23, 12, 0, tzinfo=timezone.utc)


@pytest.fixture(scope="module")
def run(env, tmp_path_factory):  # noqa: F811
    manual = Strategy("mine", "", None, (CarStrategy("leclerc", (("SOFT", 20), ("HARD", None)), contingency={"min_stint_laps": 9}),), "", "")
    o = op.optimise({"lap_time": env}, workers=1, master_seed=9, n_simulations=10, settings=op.load_settings(**SMALL), manual=[manual])
    data = tmp_path_factory.mktemp("data")
    path = records.store(o, records.optimisations_root(data), "# the report\n", created=CREATED, workers=1, timings_s={"search": 1.0})
    return o, data, records.open_optimisation(data, path.name)


def test_a_stored_run_holds_what_was_approved(run):
    o, data, rec = run
    assert sorted(f.name for f in rec.path.iterdir()) == ["final.parquet", "manifest.json", "report.md", "screening.parquet"]
    assert rec.path.name == records.new_id(o, CREATED) and rec.path.name.startswith("20261223T120000Z-2026-00-synthetic-")
    assert rec.report == "# the report\n" and records.list_optimisations(data)[0]["optimisation_id"] == rec.path.name
    s = rec.table("screening")
    for i, r in enumerate(o.rounds):                                   # every plan of every round, with what became of it
        rows = s[s["round"] == i]
        assert len(rows) == r.tested and (rows["outcome"] == "kept").sum() == r.kept
    assert {name: rec.candidate(name) for name in o.candidates} == o.candidates       # plans and rules survive the round trip
    assert rec.manifest["finalists"]["mine"]["origin"] == "manual" and rec.manifest["best"] == {"lap_time": o.best("lap_time")}
    f, ev = rec.table("final"), o.evaluations["lap_time"]
    got = f[f["strategy"] == "mine"].pivot(index="sim", columns="car_id", values="points")[list(ev.car_ids)].to_numpy()
    assert np.array_equal(got, ev.data[ev.names.index("mine"), :, :, op.F["points"]])
    with pytest.raises(ConfigError, match="no finalist"):
        rec.candidate("nobody")


def test_its_races_can_be_run_again(run, env):  # noqa: F811
    _, _, rec = run
    for name in (REFERENCE, "mine"):
        a, b = (records.reproduce(rec, env, name, sim) for sim in (0, 7))
        assert result_hash(a) != result_hash(b)
    with pytest.raises(ConfigError, match="0..9"):
        records.reproduce(rec, env, "mine", 10)


def test_changed_inputs_and_changed_results_are_refused(run, env, tmp_path):  # noqa: F811
    import shutil

    _, _, rec = run
    p = env.layers.resolve().get("pit.lane_loss_s")
    other = dataclasses.replace(env, layers=env.layers.with_overrides([dataclasses.replace(p, value=p.value + 1, layer=Layer.OVERRIDE)]))
    with pytest.raises(ConfigError, match="cannot be repeated exactly"):
        records.reproduce(rec, other, "mine", 0)
    with pytest.raises(ConfigError, match="engine"):
        records.check_environment(records.Record(rec.path, rec.manifest | {"engine_version": "older"}), env)
    bad = tmp_path / rec.path.name
    shutil.copytree(rec.path, bad)
    f = pd.read_parquet(bad / "final.parquet")
    f["pit_s"] += 0.001
    f.to_parquet(bad / "final.parquet", index=False)
    with pytest.raises(IntegrityError, match="differs from the stored one in pit_s"):
        records.reproduce(records.Record(bad, rec.manifest), env, "mine", 0)


def test_the_same_run_gets_the_same_hash_and_a_different_one_does_not(run):
    o, _, _ = run
    assert records.config_hash(o) == records.config_hash(dataclasses.replace(o, races=o.races + 1))
    assert records.config_hash(o) != records.config_hash(dataclasses.replace(o, master_seed=10))


def test_simulate_runs_the_races_compare_scores(env):  # noqa: F811
    """`f1sim simulate --strategy` and `f1sim compare` give race i of a strategy the same inputs and random numbers."""
    mine = Strategy("mine", "", None, (CarStrategy("leclerc", (("SOFT", 20), ("HARD", None))),), "", "")
    ref = tuple(plan_of(c) for c in env.reference.cars)
    cars = env.template.primary_car_indices()
    for strategy in (mine, None):
        template, layers = on_strategy_race(env, strategy)
        params, base = layers.resolve(), env.layers.resolve()
        cand = candidate_of(strategy or env.reference, env.template, ref)
        for sim in range(3):
            a = simulate_race(build_race_config(template, params.to_engine_values(parameter_deviates(params.uncertain_names(), 5, sim)), 5, sim))
            values = base.to_engine_values(parameter_deviates(base.uncertain_names(), 5, sim))
            b = simulate_race(configure(build_race_config(env.template, values, 5, sim), cars, cand))
            assert np.array_equal(a.laps.lap_time_s, b.laps.lap_time_s, equal_nan=True) and a.events == b.events
        status = {p.name: p.status for p in layers.overrides}
        yours = [n for n in status if status[n] == Status.USER_OVERRIDE]
        assert all("leclerc" in n for n in yours) and bool(yours) == (strategy is not None)     # the reference is not labelled yours


def test_command_line_inputs(tmp_path):
    f = tmp_path / "s.yaml"
    f.write_text("name: early stop\ncars:\n  leclerc:\n    stints: MEDIUM@18,HARD\n", encoding="utf-8")
    parser = argparse.ArgumentParser()
    add_arguments(parser)
    r = load_inputs(parser.parse_args(["--demo", "--strategy", str(f), "--set", "pit.lane_loss_s=25"]))
    assert r.name.startswith("demo-") and r.layers.resolve().get("pit.lane_loss_s").value == 25
    assert next(s for s in r.template.strategies if s.car_id == "ferrari:leclerc").stints[0].end_lap == 18
    for argv, text in (([], "choose a race"), (["--event", "x", "--primary-drivers", "a,b"], "only with --demo"),
                       (["--demo", "--set", "pit.lane_loss_s=25", "--set", "pit.lane_loss_s=26"], "set twice")):
        with pytest.raises(ConfigError, match=text):
            load_inputs(parser.parse_args(argv))
    with pytest.raises(SystemExit):
        parser.parse_args(["--demo", "--event", "x"])


def test_the_history_commands(run, tmp_path, capsys):
    """One data folder with an experiment, an optimiser run and an early backtest."""
    import json
    import shutil

    _, data, rec = run
    shutil.copytree(data / "optimisations", tmp_path / "optimisations")
    old = tmp_path / "backtests" / "20261112T000000Z-backtest-0"
    old.mkdir(parents=True)
    (old / "manifest.json").write_text(json.dumps({"backtest_id": old.name, "events": ["a", "b"], "n_simulations": 10, "master_seed": 1,
                                                   "model_version": "v0"}), encoding="utf-8")        # the first ones name one model
    d = ["--data-dir", str(tmp_path)]
    for seed in ("5", "6"):
        assert main(["simulate", "--demo", "-n", "4", "--seed", seed, "--name", f"run{seed}", *d]) == 0
    capsys.readouterr()
    assert main(["experiments", "list", *d]) == 0
    listing = capsys.readouterr().out
    assert rec.path.name in listing and "lap-time" in listing and "v0" in listing and "(synthetic)" in listing
    exps = sorted(p.name for p in (tmp_path / "experiments").iterdir())
    assert main(["experiments", "show", rec.path.name, *d]) == 0 and "searched joint" in capsys.readouterr().out
    assert main(["experiments", "show", exps[0], *d]) == 0 and "classification.parquet" in capsys.readouterr().out
    assert main(["experiments", "compare", *exps, *d]) == 0 and "Compared as independent runs" in capsys.readouterr().out
    assert main(["report", rec.path.name, *d]) == 0 and capsys.readouterr().out.startswith("# the report")
    out = tmp_path / "race.md"
    assert main(["inspect", exps[0], "--pick", "best", "--cars", "LEC", "--out", str(out), *d]) == 0
    assert out.read_text(encoding="utf-8").startswith("# Simulated race ")
    capsys.readouterr()
    for argv, text in ((["inspect", exps[0]], "--sim N"), (["inspect", exps[0], "--sim", "0", "--strategy", "x"], "this is an experiment"),
                       (["inspect", rec.path.name, "--sim", "0"], "choose a finalist"),
                       (["experiments", "compare", exps[0], rec.path.name], "is an optimiser run"), (["report", "nothing"], "nothing")):
        assert main([*argv, *d]) != 0
        assert text in capsys.readouterr().err, argv
