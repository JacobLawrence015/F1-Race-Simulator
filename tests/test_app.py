"""Behind the what-if page: the workers, the prepared races, the answers and the local server (D-070)."""
from __future__ import annotations

import json
import math
import os
import re
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import numpy as np
import pytest

from f1sim.app import races as app_races
from f1sim.app.answers import Answers, _words
from f1sim.app.pool import Runs, Simulator
from f1sim.app.races import SEED, Race, prepare
from f1sim.app.server import Server
from f1sim.cli.grid_commands import apply_grid
from f1sim.cli.main import main
from f1sim.errors import ConfigError, MissingDataError
from f1sim.experiments.runner import RunSpec

ROOT = Path(__file__).resolve().parent.parent
needs_data = pytest.mark.skipif(not (ROOT / "data" / "processed").is_dir(), reason="no local 2026 snapshot")
FULL = 120


@pytest.fixture(scope="module")
def sim():
    with Simulator(2) as s:
        yield s


@pytest.fixture(scope="module")
def race(demo, sim):
    """The demo race, prepared with few simulated races."""
    t, params = demo.template, demo.layers.resolve()
    by_car = {e.car_id: e for e in t.entries}
    page = {"race": t.event_id, "name": t.event_name, "starters": [
        {"driver": by_car[c].driver_id, "code": by_car[c].driver_code, "name": by_car[c].driver_id.title(), "team_name": by_car[c].team_id.title(),
         "qualifying": i, "pit_lane": False} for i, c in enumerate(t.grid, 1)]}
    return Race(page, t, params, sim.finish(sim.start(RunSpec(t, params, SEED, FULL), 0, FULL)))


@pytest.fixture
def answers(race, sim):
    return Answers({race.template.event_id: race}, sim)


def same_numbers(side: dict, result, driver_id: str, confidence: float = 0.95) -> None:
    """One side of an answer against the statistics that `f1sim simulate` prints for the same run."""
    from f1sim.reporting.stats import driver_stats, team_stats

    entries, table = result.frames["entries"], result.frames["classification"]
    d = next(s for s in driver_stats(table, entries, confidence) if s.driver_id == driver_id)
    points = team_stats(table, entries, d.team_id, confidence).constructors_points
    assert (side["win"], side["podium"], side["finish"], side["team_points"], side["out"]) == pytest.approx(
        (d.p_win.value, d.p_podium.value, d.mean_position.value, points.value, d.p_not_classified.value), rel=1e-12, abs=1e-12)
    places = table.loc[table["car_index"] == d.car_index, "position"].astype("Float64")
    assert side["places"] == pytest.approx([float((places == k).sum()) / d.n for k in range(1, len(entries) + 1)], abs=1e-12)


def test_both_sides_of_an_answer_are_ordinary_runs(demo, answers):
    from f1sim.experiments.experiment import run_experiment

    t = demo.template
    real = run_experiment(t, demo.layers, n_simulations=FULL, master_seed=SEED)
    entry = {e.car_id: e for e in t.entries}
    for slot, place in ((1, 9), (len(t.grid), 1)):                            # the pole sitter back, the last starter to the front
        e = entry[t.grid[slot - 1]]
        a = answers.ask(t.event_id, e.driver_id, place)
        moved = run_experiment(apply_grid(t, f"{e.driver_code}={place}", None), demo.layers, n_simulations=FULL, master_seed=SEED)
        assert (a["start"], a["place"], a["n"], a["full"]) == (slot, place, FULL, FULL)
        same_numbers(a["before"], real, e.driver_id)
        same_numbers(a["after"], moved, e.driver_id)
        assert a["change"]["finish"] == pytest.approx(a["after"]["finish"] - a["before"]["finish"])
        assert (a["change"]["finish"] > 0) == (place > slot) and abs(a["change"]["finish"]) > a["give_or_take"]["finish"]


def test_an_answer_sharpens_and_does_not_depend_on_the_steps(race, answers, sim):
    event, driver = race.template.event_id, race.page["starters"][0]["driver"]
    steps = [answers.ask(event, driver, 8, n) for n in (20, 50, FULL)]
    at_once = Answers({event: race}, sim).ask(event, driver, 8)
    assert steps[-1] == at_once
    assert [s["n"] for s in steps] == [20, 50, FULL] and all(s["before"] == at_once["before"] for s in steps)
    assert steps[0]["give_or_take"]["team_points"] > steps[-1]["give_or_take"]["team_points"] > 0
    for s in steps:
        shares = [*s["after"]["places"], s["after"]["out"], s["after"]["win"], s["after"]["podium"]]
        assert all(0 <= x <= 1 for x in shares)
        assert all(s["change"][k] == pytest.approx(s["after"][k] - s["before"][k]) for k in s["change"])
    assert answers.ask(event, driver, 8, 20) == steps[0]                      # asked again: the same races


def test_a_first_impression_is_never_impossible(race, answers):
    """From very few races: no win without a podium, nothing below zero (found by asking about every starter of the season)."""
    for k, starter in enumerate(race.page["starters"]):
        a = answers.ask(race.template.event_id, starter["driver"], len(race.template.grid) - k, 10)["after"]
        assert 0 <= a["win"] == a["places"][0] <= a["podium"] == pytest.approx(sum(a["places"][:3])) and min(*a["places"], a["out"], a["team_points"]) >= 0


@pytest.mark.parametrize("finish, points, says", [
    ((1.52, 0.09), (-4.02, 0.28), "Lawson would finish about 1.5 places further back on average, and Racing Bulls would score about 4.0 fewer points."),
    ((-0.61, 0.07), (0.55, 0.08), "Lawson would finish about 0.6 places further up on average, and Racing Bulls would score about 0.6 more points."),
    ((-0.3, 0.1), (0.2, 0.25), "Lawson would finish about 0.3 places further up on average, with no clear change in Racing Bulls points."),
    ((0.05, 0.02), (0.3, 0.1), "Racing Bulls would score about 0.3 more points, with no clear change in where Lawson finishes."),
    ((0.09, 0.01), (0.0, 0.0), "No clear difference from where Lawson really started."),            # clear, but too small to mention
    ((2.0, None), (0.0, 0.0), "No clear difference from where Lawson really started."),             # one race says nothing about luck
    ((None, None), (0.0, 0.0), "No clear difference from where Lawson really started."),            # never classified
])
def test_a_change_is_stated_only_when_it_is_clear(finish, points, says):
    change, within = ({"finish": f, "team_points": p} for f, p in zip(finish, points))
    assert _words("Lawson", "Racing Bulls", change, within, 1000, 1000)[0] == says


def test_the_margin_says_how_many_races_are_behind_it():
    change, within = {"finish": 1.0, "team_points": 1.0}, {"finish": 0.03, "team_points": 0.26}
    assert _words("A", "B", change, within, 1000, 1000)[1] == "Give or take 0.03 places and 0.26 points, from luck across 1,000 simulated races."
    assert _words("A", "B", change, within, 200, 1000)[1] == "Give or take 0.03 places and 0.26 points, from luck across 200 of 1,000 simulated races."


def test_the_real_start_needs_no_simulation(race):
    second = race.page["starters"][1]["driver"]
    a = Answers({race.template.event_id: race}, None).ask(race.template.event_id, second, 2, 10)
    assert a["before"] == a["after"] and a["n"] == FULL
    assert set(a["change"].values()) == {0.0} and set(a["give_or_take"].values()) == {0.0}
    assert a["sentence"].startswith("This is where ") and a["margin"] == ""


def test_a_car_that_is_never_classified_has_no_average_finish(race):
    out = Runs(np.full_like(race.normal.position, np.nan), race.normal.points)
    a = Answers({race.template.event_id: Race(race.page, race.template, race.params, out)}, None).ask(
        race.template.event_id, race.page["starters"][0]["driver"], 1)
    assert a["before"]["finish"] is None and a["change"]["finish"] is None and a["before"]["out"] == 1
    json.dumps(a, allow_nan=False)


def test_the_examples_are_the_real_grid_drops_the_biggest_first():
    def race(name: str, *qualifying: int | None) -> Race:
        return Race({"race": name, "starters": [{"driver": f"{name}{i}", "qualifying": q} for i, q in enumerate(qualifying, 1)]}, None, None, None)

    races = {"a": race("a", 3, 1, 2, None), "b": race("b", 1, 2, 5, 6, 7, 3, 4), "c": race("c", 2, 3, 4, 5, 1, None)}
    examples = Answers(races, None).overview()["examples"]           # a: one place lost at most. b: two drops of three. c: one of four
    assert [tuple(e.values()) for e in examples] == [("c", "c5", 1), ("b", "b6", 3), ("b", "b7", 4)]


def test_a_question_without_an_answer_is_refused(race, answers):
    event, driver, last = race.template.event_id, race.page["starters"][0]["driver"], len(race.template.grid)
    for bad in (("2026-99-nowhere", driver, 2), (event, "nobody", 2), (event, driver, 0), (event, driver, last + 1),
                (event, driver, 2, 0), (event, driver, 2, FULL + 1)):
        with pytest.raises(ConfigError):
            answers.ask(*bad)


def test_a_dropped_question_frees_the_workers(race, answers, sim):
    jobs = sim.start(RunSpec(race.template, race.params, SEED, 2000), 0, 2000)
    assert sim.finish(jobs, stop=lambda: True) is None
    assert sum(j.cancelled() for j in jobs) > len(jobs) / 2
    event, driver = race.template.event_id, race.page["starters"][0]["driver"]
    assert answers.ask(event, driver, 5, stop=lambda: True) is None
    assert answers.ask(event, driver, 5)["n"] == FULL                         # and it can be asked again


MAIN = """
import time
from f1sim.app.pool import Simulator
if __name__ == "__main__":
    sim = Simulator(1)
    sim._pool.submit(int).result()
    print(*sim._pool._processes, flush=True)
    time.sleep(60)
"""


@pytest.mark.windows
@pytest.mark.skipif(os.name != "nt", reason="looks for the process with a Windows command")
def test_no_worker_outlives_a_main_process_that_is_ended_from_outside(tmp_path):
    (tmp_path / "main.py").write_text(MAIN, encoding="utf-8")
    main = subprocess.Popen([sys.executable, str(tmp_path / "main.py")], stdout=subprocess.PIPE, text=True, cwd=ROOT,
                            env={**os.environ, "PYTHONPATH": str(ROOT)})
    try:
        worker = main.stdout.readline().strip()
    finally:
        main.kill()
        main.communicate()
    listed = lambda: worker in subprocess.run(["tasklist", "/FI", f"PID eq {worker}", "/FO", "CSV", "/NH"], capture_output=True, text=True).stdout  # noqa: E731
    until = time.monotonic() + 10
    while (left := listed()) and time.monotonic() < until:
        time.sleep(0.1)
    assert worker.isdigit() and not left


def test_a_prepared_race_comes_back_from_its_file_until_something_changes(race, tmp_path):
    path = tmp_path / "app" / "demo.json"
    assert app_races._load(path, "key") is None
    app_races._save(path, "key", race)
    back = app_races._load(path, "key")
    assert (back.page, back.template, back.params.content_hash) == (race.page, race.template, race.params.content_hash)
    assert np.array_equal(back.normal.position, race.normal.position, equal_nan=True) and np.array_equal(back.normal.points, race.normal.points)
    assert app_races._load(path, "another key") is None
    path.write_text(path.read_text(encoding="utf-8")[:-40], encoding="utf-8")
    assert app_races._load(path, "key") is None


def test_the_key_follows_the_data_the_model_and_the_seed(monkeypatch):
    key = app_races._key("2026@a", None)
    assert key == app_races._key("2026@a", None)
    others = {app_races._key("2026@b", None), app_races._key("2026@a", "no history")}
    for name, value in (("CURRENT_MODEL", "v1"), ("SEED", 2), ("RACES", 10)):
        with monkeypatch.context() as m:
            m.setattr(app_races, name, value)
            others.add(app_races._key("2026@a", None))
    assert len(others | {key}) == 6


@pytest.fixture
def server(answers):
    with Server(0) as s:
        s.answers = answers
        thread = threading.Thread(target=s.serve_forever, kwargs={"poll_interval": 0.02})
        thread.start()
        yield s
        s.shutdown()
        thread.join()


def get(server, path: str, **headers) -> tuple[int, dict]:
    try:
        with urllib.request.urlopen(urllib.request.Request(server.url + path, headers=headers), timeout=60) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as error:
        return error.code, json.load(error)


def test_the_server_gives_the_answers_and_says_what_is_wrong(race, answers, server):
    event, driver = race.template.event_id, race.page["starters"][0]["driver"]
    status, listed = get(server, "/api/races")
    assert status == 200 and listed["races"] == [race.page]
    question = f"/api/answer?race={event}&driver={driver}&place=4"
    assert get(server, question) == (200, answers.ask(event, driver, 4))
    assert get(server, question + "&n=30") == (200, answers.ask(event, driver, 4, 30))
    for path, code in ((f"/api/answer?race={event}&driver={driver}", 400), (question + "&n=many", 400), (question + "&n=0", 400),
                       ("/api/answer?race=x&driver=y&place=1", 400), ("/page.html", 404), ("/../pyproject.toml", 404)):
        status, said = get(server, path)
        assert status == code and said["error"], path
    assert get(server, "/api/races", Host="example.com")[0] == 403
    assert get(server, "/api/races", Host=f"localhost:{server.server_port}")[0] == 200


def test_the_page_needs_nothing_from_anywhere_else(server):
    with urllib.request.urlopen(server.url, timeout=60) as r:
        page, kind, allowed = r.read().decode("utf-8"), r.headers["Content-Type"], r.headers["Content-Security-Policy"]
    assert kind == "text/html; charset=utf-8" and page.startswith("<!doctype html>")
    assert "default-src 'none'" in allowed and "connect-src 'self'" in allowed and "http" not in allowed
    linked = re.findall(r"""(?:src|href|action)\s*=\s*["']([^"']*)|url\(([^)]*)|@import|fetch\(["'`]([^"'`]*)""", page)
    assert [a or b or c for a, b, c in linked if not (a or b or c).startswith("data:")] == []


def test_only_this_computer_can_reach_it_and_a_port_is_never_shared(server):
    assert server.server_address[0] == "127.0.0.1"
    with pytest.raises(ConfigError, match="already running in another window"):
        Server(server.server_port)
    with pytest.raises(ConfigError, match="port"):
        Server(99999)


def test_hanging_up_drops_the_question(race, answers, server, monkeypatch):
    came_back, ask = [], answers.ask
    monkeypatch.setattr(answers, "ask", lambda *a, **k: came_back.append(ask(*a, **k)) or came_back[-1])
    with socket.create_connection(server.server_address) as s:
        s.sendall(f"GET /api/answer?race={race.template.event_id}&driver={race.page['starters'][0]['driver']}&place=11 HTTP/1.1\r\n"
                  "Host: 127.0.0.1\r\n\r\n".encode())
        time.sleep(0.1)
    until = time.monotonic() + 20
    while not came_back and time.monotonic() < until:
        time.sleep(0.02)
    assert came_back == [None]


def test_the_command_opens_the_page_and_ends_on_ctrl_c(race, monkeypatch, capsys):
    opened = []
    monkeypatch.setattr("f1sim.cli.app_commands.latest_snapshot", lambda *_: None)
    monkeypatch.setattr("f1sim.app.races.prepare", lambda *_, **__: {race.page["race"]: race})
    monkeypatch.setattr("webbrowser.open", opened.append)

    def ctrl_c(_):
        raise KeyboardInterrupt

    monkeypatch.setattr(Server, "serve_forever", ctrl_c)
    assert main(["app", "--port", "0", "--workers", "1"]) == 0
    assert len(opened) == 1 and opened[0].startswith("http://127.0.0.1:")
    said = capsys.readouterr().out
    assert f"Ready at {opened[0]}" in said and said.endswith("Stopped.\n")
    assert main(["app", "--port", "0", "--workers", "1", "--no-browser"]) == 0 and len(opened) == 1


@needs_data
@pytest.mark.integration
def test_a_real_race_gives_the_numbers_of_the_simulate_command(sim, tmp_path, monkeypatch, capsys):
    from f1sim.data.snapshot import latest_snapshot
    from f1sim.estimation.models import ModelBuilder
    from f1sim.experiments import experiment

    monkeypatch.chdir(ROOT)
    monkeypatch.setattr(app_races, "RACES", 30)
    event, said, results = "2026-04-miami", [], []
    snapshot = latest_snapshot(ROOT / "data", 2026)
    prepared = prepare(snapshot, tmp_path, sim, say=said.append, only=(event,))
    assert list(prepared) == [event] and [p.name for p in tmp_path.iterdir()] == [f"{event}.json"] and len(said) == 2
    with monkeypatch.context() as m:                                          # the second time it only reads the file
        m.setattr(ModelBuilder, "build", lambda *a, **k: pytest.fail("built again"))
        again = prepare(snapshot, tmp_path, sim, say=said.append, only=(event,))
    assert len(said) == 2

    with pytest.raises(MissingDataError, match="no completed race"):
        prepare(snapshot, tmp_path, sim, only=())

    page = again[event].page
    assert page["name"] == "Miami Grand Prix" and page["round"] == 4 and len(page["starters"]) == len(again[event].template.grid)
    assert [s["code"] for s in page["starters"] if s["pit_lane"]] == ["HAD"] == [page["starters"][-1]["code"]]           # behind the grid
    russell = next(s for s in page["starters"] if s["driver"] == "russell")
    assert (russell["code"], russell["name"], russell["team"], russell["team_name"]) == ("RUS", "Russell", "mercedes", "Mercedes")

    run = experiment.run_experiment
    monkeypatch.setattr(experiment, "run_experiment", lambda *a, **k: results.append(run(*a, **k)) or results[-1])
    command = ["simulate", "--event", event, "-n", "30", "--seed", str(SEED), "--workers", "1", "--no-store"]
    assert main(command) == 0 and main([*command, "--grid", "RUS=12"]) == 0
    capsys.readouterr()
    for races in (prepared, again):
        a = Answers(races, sim).ask(event, "russell", 12)
        same_numbers(a["before"], results[0], "russell")
        same_numbers(a["after"], results[1], "russell")
        assert not math.isnan(a["change"]["finish"])
