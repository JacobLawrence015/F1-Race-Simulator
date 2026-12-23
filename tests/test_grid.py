"""The starting order of a run: official, computed, your own, or a few moves (brief 7.4 and 13; D-068)."""
from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from f1sim.cli.grid_commands import apply_grid
from f1sim.cli.main import main
from f1sim.data.grid import moved, start_order
from f1sim.errors import ConfigError, MissingDataError

ROOT = Path(__file__).resolve().parent.parent
needs_data = pytest.mark.skipif(not (ROOT / "data" / "processed").is_dir(), reason="no local 2026 snapshot")


class View:
    """Just the tables a test gives it."""

    def __init__(self, **tables):
        self.tables = tables

    def table(self, name, **kw):
        return self.tables.get(name, pd.DataFrame({"session_id": [], "driver_id": [], "position": [], "import_id": [], "retrieved_at": []}))


def test_moves_keep_the_others_in_order():
    assert moved(("a", "b", "c", "d"), {"d": 1, "a": 3}) == ("d", "b", "a", "c")
    assert moved(("a", "b", "c"), {}) == ("a", "b", "c")
    for bad in ({"a": 1, "b": 1}, {"a": 0}, {"a": 4}, {"z": 1}):
        with pytest.raises(ConfigError):
            moved(("a", "b", "c"), bad)


def test_pit_lane_starters_go_behind_in_qualifying_order():
    rows = pd.DataFrame({"driver_id": ["p", "q", "r", "s", "t"], "position": [2, None, 1, None, None], "car_number": [1, 2, 3, 4, 5],
                         "pit_lane_start": [False, True, False, True, True]})
    assert start_order(rows, {"q": 9, "s": 4}) == ["r", "p", "s", "q", "t"]                     # t set no time
    with pytest.raises(ConfigError, match="share a grid position: p, r"):
        start_order(rows.assign(position=[1, None, 1, None, None]))


def _user(template, order, when="2026-12-01", name="one"):
    return pd.DataFrame({"driver_id": order, "position": range(1, len(order) + 1), "pit_lane_start": False, "import_id": name,
                         "retrieved_at": pd.Timestamp(when, tz="UTC")})


def test_only_the_grid_of_the_template_changes(demo):
    t, codes = demo.template, {e.car_id: e.driver_code for e in demo.template.entries}
    last = t.grid[-1]
    got = apply_grid(t, f"{codes[last].lower()}=1", None)
    assert got.grid == (last, *t.grid[:-1]) and got.grid_kind == "user"
    assert {**got.to_dict(), "grid": 0, "grid_kind": 0} == {**t.to_dict(), "grid": 0, "grid_kind": 0}
    assert apply_grid(t, None, None) is t and apply_grid(t, "official", None) is t
    for bad in ("LEC", "LEC=", "nobody=3", "LEC=1,leclerc=2", "user", "computed"):
        with pytest.raises(ConfigError):
            apply_grid(t, bad, None)


def test_your_imported_grid_must_place_every_starter_and_the_newest_counts(demo):
    t = demo.template
    drivers = [c.split(":")[1] for c in t.grid]
    back = drivers[::-1]
    view = View(user_grid=pd.concat([_user(t, back, "2026-12-02", "two"), _user(t, drivers)]))
    got = apply_grid(t, "user", view)
    assert [c.split(":")[1] for c in got.grid] == back and got.grid_kind == "user"
    with pytest.raises(ConfigError, match=f"leaves out {drivers[0]}"):
        apply_grid(t, "user", View(user_grid=_user(t, drivers[1:])))
    with pytest.raises(ConfigError, match="names stranger"):
        apply_grid(t, "user", View(user_grid=_user(t, drivers + ["stranger"])))
    with pytest.raises(MissingDataError, match="no user grid known before the race"):
        apply_grid(t, "user", View())


def test_a_better_slot_helps_on_the_same_random_numbers(demo):
    from f1sim.experiments.runner import RunSpec, run_simulations

    params, front = demo.layers.resolve(), demo.template.primary_car_indices()[0]
    code = demo.template.entries[front].driver_code
    mean = {}
    for slot in (1, len(demo.template.grid)):
        c = run_simulations(RunSpec(apply_grid(demo.template, f"{code}={slot}", None), params, 3, 60), detail=False)["classification"]
        table = pd.DataFrame({k: c[k] for k in ("car_id", "position")}) if "car_id" in c else pd.DataFrame({"car_id": list(demo.template.car_ids) * 60, "position": c["position"]})
        mean[slot] = table.loc[table["car_id"] == demo.template.car_ids[front], "position"].mean()
    assert mean[1] < mean[len(demo.template.grid)] - 1


@needs_data
@pytest.mark.integration
def test_grid_show_and_a_moved_start_from_the_command_line(capsys, monkeypatch):
    monkeypatch.chdir(ROOT)
    assert main(["grid", "show", "--event", "2026-19-rodriguez"]) == 0
    out = capsys.readouterr().out
    assert "official" in out and "computed" in out and "pit lane" in out
    assert main(["simulate", "--event", "2026-19-rodriguez", "--grid", "HAM=22", "-n", "3", "--seed", "1", "--workers", "1", "--no-store"]) == 0
    assert "grid: user" in capsys.readouterr().out


def test_a_comparison_names_the_grid_that_changed(tmp_path, capsys):
    for extra in ([], ["--grid", "HAM=6", "--name", "back"]):
        assert main(["simulate", "--demo", "-n", "6", "--seed", "4", "--data-dir", str(tmp_path), *extra]) == 0
    runs = sorted((p.name for p in (tmp_path / "experiments").iterdir()), key=lambda n: "back" in n)
    capsys.readouterr()
    assert main(["experiments", "compare", *runs, "--data-dir", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "- **Grid:** HAM P" in out and "against P6" in out and "inputs are the same" not in out
