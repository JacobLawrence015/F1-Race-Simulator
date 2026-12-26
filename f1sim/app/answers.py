"""What would have changed if a driver had started somewhere else (DECISIONS.md D-070; MATHS.md section 15).

Both sides of an answer are forecasts of the current model: one from the real starting grid, one from the grid with that
driver moved and the others in their order (`--grid CODE=PLACE`). Race `i` of both uses the same random numbers.
"""
from __future__ import annotations

import math
from collections import OrderedDict
from threading import Lock
from typing import Any, Callable

import numpy as np

from f1sim.app.pool import Runs, Simulator
from f1sim.app.races import SEED, Race
from f1sim.cli.grid_commands import apply_grid
from f1sim.config.layers import load_defaults
from f1sim.errors import ConfigError
from f1sim.estimation.models import CURRENT_MODEL
from f1sim.experiments.runner import RunSpec
from f1sim.reporting.history import difference

KEPT = 64         # questions whose simulated races stay in memory, about 0.35 MB each
WORTH_SAYING = 0.095      # places or points: a clear but smaller change is not worth a sentence
DROP = 3          # places lost between qualifying and the start that make a good example


def _per_race(runs: Runs, car: int, team: list[int]) -> dict[str, np.ndarray]:
    """One value per simulated race. The finishing place is missing when the car is not classified."""
    place = runs.position[:, car]
    return {"win": (place == 1).astype(float), "podium": (place <= 3).astype(float), "finish": place,
            "team_points": runs.points[:, team].sum(axis=1)}


def _averages(runs: Runs, car: int, team: list[int]) -> np.ndarray:
    """The share of races in which the car finished 1st, 2nd, ... last, then in which it was not classified; its average
    finish; its team's average points."""
    place = runs.position[:, car]
    finished = place[np.isfinite(place)]
    return np.array([*(np.mean(place == k) for k in range(1, runs.position.shape[1] + 1)), np.mean(np.isnan(place)),
                     finished.mean() if finished.size else math.nan, runs.points[:, team].sum(axis=1).mean()])


def _side(averages: np.ndarray) -> dict[str, Any]:
    *places, out, finish, points = averages.tolist()
    return {"win": places[0], "podium": sum(places[:3]), "finish": _known(finish), "team_points": points, "places": places, "out": out}


def _known(x: float) -> float | None:
    return x if math.isfinite(x) else None


def _words(name: str, team: str, change: dict[str, float | None], within: dict[str, float | None], n: int, full: int) -> tuple[str, str]:
    """The answer in one sentence, and how far luck could move it."""
    def clear(key: str) -> bool:
        return None not in (change[key], within[key]) and abs(change[key]) > within[key] and abs(change[key]) >= WORTH_SAYING

    finish, points = change["finish"], change["team_points"]
    moves = clear("finish") and f"{name} would finish about {abs(finish):.1f} places further {'back' if finish > 0 else 'up'} on average"
    scores = clear("team_points") and f"{team} would score about {abs(points):.1f} {'more' if points > 0 else 'fewer'} points"
    sentence = (f"{moves}, and {scores}." if moves and scores else f"{moves}, with no clear change in {team} points." if moves else
                f"{scores}, with no clear change in where {name} finishes." if scores else f"No clear difference from where {name} really started.")
    places, points = (f"{within[key] or 0:.2f}" for key in ("finish", "team_points"))         # with one decimal, 0.15 give or take 0.03 looks unclear
    races = f"{n:,} simulated races" if n == full else f"{n:,} of {full:,} simulated races"
    return sentence, f"Give or take {places} places and {points} points, from luck across {races}."


class Answers:
    """Answers questions about prepared races, and remembers the simulated races of the latest ones."""

    def __init__(self, races: dict[str, Race], sim: Simulator) -> None:
        self.races, self._sim = races, sim
        self._confidence = load_defaults()[0].confidence_level
        self._asked: OrderedDict[tuple[str, str, int], Runs] = OrderedDict()
        self._lock = Lock()

    def overview(self) -> dict[str, Any]:
        """What can be asked: the races, and the starters of each in their real order. The examples are the real grid drops,
        the biggest first: what if that driver had started where they qualified?"""
        drops = [(start - who["qualifying"], who["qualifying"], race_id, who["driver"]) for race_id, race in self.races.items()
                 for start, who in enumerate(race.page["starters"], 1) if who["qualifying"] and start - who["qualifying"] >= DROP]
        return {"model": CURRENT_MODEL, "races": [race.page for race in self.races.values()],
                "examples": [{"race": race_id, "driver": driver, "place": place}
                             for _, place, race_id, driver in sorted(drops, key=lambda d: (-d[0], d[1]))]}

    def ask(self, race_id: str, driver: str, place: int, n: int | None = None, stop: Callable[[], bool] = lambda: False) -> dict[str, Any] | None:
        """The forecast before and after moving `driver` to `place`, from `n` simulated races of the moved start (default: all).
        None if `stop()` became true first. With fewer races than all, "after" is the full forecast from the real start
        plus the change over the `n` races both have, so "before" never moves while the answer sharpens."""
        race = self.races.get(race_id)
        if race is None:
            raise ConfigError(f"no prepared race {race_id!r}")
        entries, full = race.template.entries, len(race.normal)
        car = next((k for k, e in enumerate(entries) if e.driver_id == driver), None)
        if car is None:
            raise ConfigError(f"{driver!r} is not a starter of {race_id}")
        n = full if n is None else n
        if not 1 <= place <= len(entries) or not 1 <= n <= full:
            raise ConfigError(f"place must be between 1 and {len(entries)}, and n between 1 and {full}")
        start = race.template.grid.index(entries[car].car_id) + 1
        if place == start:
            n, runs = full, race.normal
        else:
            runs = self._runs(race, driver, place, n, stop)
        if runs is None:
            return None
        team = [k for k, e in enumerate(entries) if e.team_id == entries[car].team_id]
        same = race.normal.first(n)                                                  # the same random numbers as `runs`
        real = _averages(race.normal, car, team)
        moved = _averages(runs, car, team) + (real - _averages(same, car, team))     # exactly those of `runs` once n is all
        before, after = _side(real), _side(np.maximum(moved, 0))                     # with few races a share can fall below 0
        x, y = _per_race(same, car, team), _per_race(runs, car, team)
        paired = {k: difference(x[k], y[k], True, self._confidence) for k in x}
        change = {k: None if None in (before[k], after[k]) else after[k] - before[k] for k in x}
        within = {k: _known(e.high - e.value) for k, e in paired.items()}
        who = race.page["starters"][start - 1]
        sentence, margin = _words(who["name"], who["team_name"], change, within, n, full) if place != start else (
            f"This is where {who['name']} really started. Pick another place to see what changes.", "")
        return {"race": race_id, "driver": driver, "place": place, "start": start, "n": n, "full": full, "sentence": sentence,
                "margin": margin, "before": before, "after": after, "change": change, "give_or_take": within}

    def _runs(self, race: Race, driver: str, place: int, n: int, stop: Callable[[], bool]) -> Runs | None:
        """The first `n` races from the moved start, going on from those already simulated."""
        question = (race.template.event_id, driver, place)
        with self._lock:
            runs = self._asked.get(question)
        done = 0 if runs is None else len(runs)
        if done < n:
            spec = RunSpec(apply_grid(race.template, f"{driver}={place}", None), race.params, SEED, len(race.normal))
            more = self._sim.finish(self._sim.start(spec, done, n), stop)
            if more is None:
                return None
            runs = more if runs is None else Runs.join([runs, more])
            with self._lock:
                self._asked[question] = runs
                self._asked.move_to_end(question)
                if len(self._asked) > KEPT:
                    self._asked.popitem(last=False)
        return runs.first(n)
