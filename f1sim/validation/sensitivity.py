"""Which estimates matter (brief 8, 14; MATHS.md 18; DECISIONS.md D-063).

Each estimated or assumed parameter is moved down and up by one step, and the same races are run again: simulation i
keeps its random numbers and its draw of every other parameter. The change in the outcome is then paired, simulation by
simulation. A step is one standard deviation where the parameter has one, and a stated judgement otherwise
(`config/sensitivity.yaml`).

The outcome is the primary team's points, or with two arms (a strategy and the plan it is compared with) the points the
first gains over the second. Parameters that exist once per team or driver are moved for each primary car, and together
for all the others; car pace is moved for every team by itself.
"""
from __future__ import annotations

import dataclasses
import math
import multiprocessing as mp
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Sequence

import numpy as np
import pandas as pd

from f1sim.config.layers import LayeredParameters, read_yaml
from f1sim.engine.race import simulate_race
from f1sim.errors import ConfigError, IntegrityError
from f1sim.experiments.assemble import build_race_config
from f1sim.models.params import Layer, Origin, Param, ResolvedParameterSet, Status, t4_deviate
from f1sim.models.seeding import parameter_deviates
from f1sim.models.template import RaceTemplate
from f1sim.reporting.stats import mean_interval

SENSITIVITY_PATH = Path(__file__).resolve().parent.parent / "config" / "sensitivity.yaml"
Arm = tuple[RaceTemplate, LayeredParameters]


@dataclass(frozen=True)
class Steps:
    relative: dict[str, float]
    steps: dict[str, dict]
    skip: dict[str, str]


def load_steps(path: Path | None = None) -> Steps:
    path = Path(path or SENSITIVITY_PATH)
    raw = read_yaml(path)
    try:
        out = Steps({k: float(v) for k, v in raw["default_relative"].items()}, dict(raw["steps"]), dict(raw["skip"]))
        if set(out.relative) != {"estimated", "assumed"}:
            raise ValueError("default_relative needs estimated and assumed")
        for name, s in out.steps.items():
            if len({"relative", "absolute"} & set(s)) != 1 or not float(s.get("relative", s.get("absolute"))) > 0 or not s.get("why"):
                raise ValueError(f"{name}: give relative or absolute, above 0, and why")
    except (AttributeError, KeyError, TypeError, ValueError) as exc:
        raise ConfigError(f"{path.name}: malformed ({exc})") from None
    return out


def _match(name: str, table: dict):
    return table.get(name) or next((v for k, v in table.items() if k.endswith(".") and name.startswith(k)), None)


@dataclass(frozen=True)
class Knob:
    """One thing to move: a parameter, or the same parameter of several teams or drivers together."""

    label: str
    status: str
    value: str
    step: str                    # how far, in words
    stated: bool                 # the step is a standard deviation from the data, not a judgement
    down: tuple[Param, ...]
    up: tuple[Param, ...]


def _numeric(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _moved(p: Param, step: float, relative: bool) -> Param | None:
    """`p` with its value moved by `step`; whole numbers stay whole, and nothing crosses 0 or a probability's 1."""
    def one(v):
        if isinstance(v, int):
            d = max(1, round(abs(v * step))) if relative else max(1, round(abs(step)))
            return max(1 if v >= 1 else 0, v + (d if step > 0 else -d))
        new = v * (1.0 + step) if relative else v + step
        if v >= 0 and not p.name.startswith(("pace.", "tyre.")):
            new = max(0.0, new)
        return min(1.0, new) if p.units == "probability" else new

    new = tuple(one(v) for v in p.value) if isinstance(p.value, (tuple, list)) else one(p.value)
    old = tuple(p.value) if isinstance(p.value, (tuple, list)) else p.value
    if new == old:
        return None
    return dataclasses.replace(p, value=new, layer=Layer.OVERRIDE, status=Status.ASSUMED, origin=Origin.DEFAULT, source="sensitivity")


def _text(v) -> str:
    if isinstance(v, (tuple, list)):
        return "(" + ", ".join(_text(x) for x in v[:4]) + (", ..." if len(v) > 4 else "") + ")"
    return f"{v:.4g}" if isinstance(v, float) else str(v)


def find_knobs(template: RaceTemplate, layers: LayeredParameters, steps: Steps) -> tuple[list[Knob], dict[str, str]]:
    """Everything that can be moved, and what cannot with the reason."""
    mine = {e.driver_id for i, e in enumerate(template.entries) if i in template.primary_car_indices()}
    teams = {e.team_id: any(x.driver_id in mine for x in template.entries if x.team_id == e.team_id) for e in template.entries}
    drivers = {e.driver_id: e.driver_id in mine for e in template.entries}
    overridden = {p.name for p in layers.overrides}
    skipped: dict[str, str] = {}
    groups: dict[str, list[tuple[Param, Param | None, Param | None, str, bool]]] = {}
    for p in layers.resolve():
        if p.is_missing or p.status not in (Status.ESTIMATED, Status.ASSUMED):
            continue
        why = _match(p.name, steps.skip)
        values = p.value if isinstance(p.value, (tuple, list)) else (p.value,)
        if why is None and p.name in overridden:
            why = "set by the run itself"
        if why is None and not (values and all(_numeric(v) for v in values)):
            why = "not a number"
        if why is not None:
            skipped[p.name] = why
            continue
        special = _match(p.name, steps.steps)
        if p.uncertainty is not None and p.uncertainty.sd:
            size, relative, stated = p.uncertainty.sd * (t4_deviate(1.0) if p.uncertainty.kind == "t4" else 1.0), False, True
            words = f"one sd, {size:.3g} {p.units}"
        elif special:
            relative, stated = "relative" in special, False
            size = float(special["relative" if relative else "absolute"])
            words = f"{size:.0%}" if relative else f"{size:g} {p.units}"
        else:
            size, relative, stated = steps.relative[p.status.value], True, False
            words = f"{size:.0%}"
        down, up = _moved(p, -size, relative), _moved(p, size, relative)
        if down is None and up is None:
            skipped[p.name] = "its value is 0, and no step is set for it"
            continue
        family, _, last = p.name.rpartition(".")
        owners = teams if last in teams else drivers if last in drivers else None
        alone = owners is None or owners[last] or family == "pace.car_offset_s"
        key = p.name if alone else f"{family}: the other {sum(not v for v in owners.values())} {'teams' if owners is teams else 'drivers'}"
        groups.setdefault(key, []).append((p, down, up, words, stated))
    knobs = []
    for label, items in groups.items():
        values, words = [_text(p.value) for p, *_ in items], sorted({w for *_, w, _ in items})
        knobs.append(Knob(label, items[0][0].status.value, values[0] if len(set(values)) == 1 else "various", words[0] if len(words) == 1 else
                          "one sd each" if items[0][4] else "various", items[0][4],
                          tuple(d for _, d, *_ in items if d is not None), tuple(u for _, _, u, *_ in items if u is not None)))
    return knobs, skipped


_ARMS: list[list[tuple[RaceTemplate, ResolvedParameterSet]]] = []


def _init(arms) -> None:
    global _ARMS
    _ARMS = arms


def _job(job: tuple[int, int, int, int]) -> np.ndarray:
    """Points and place (a car not classified counts as last) of the primary cars: (settings, simulations, cars, 2)."""
    first, last, setting, seed = job
    arms = _ARMS[setting]
    cars = arms[0][0].primary_car_indices()
    out = np.empty((len(arms), last - first, len(cars), 2))
    for a, (template, params) in enumerate(arms):
        names = params.uncertain_names()
        for sim in range(first, last):
            res = simulate_race(build_race_config(template, params.to_engine_values(parameter_deviates(names, seed, sim)), seed, sim))
            if res.integrity_failures:
                bad = res.integrity_failures[0]
                raise IntegrityError(f"simulation {sim}, setting {setting}: {bad.check}: {bad.message}")
            c = res.classification
            for k, i in enumerate(cars):
                out[a, sim - first, k] = c.points[i], c.position[i] if c.classified[i] else len(template.entries)
    return out


@dataclass(frozen=True)
class Sensitivity:
    knobs: tuple[Knob, ...]
    skipped: dict[str, str]
    cars: tuple[str, ...]
    data: np.ndarray               # (1 + 2 x knobs, arms, simulations, cars, 2): as estimated, then down and up of each knob
    n_simulations: int
    master_seed: int
    confidence: float

    def outcome(self, setting: int) -> np.ndarray:
        """Per simulation: the team's points, or the first arm's points minus the second's."""
        points = self.data[setting, ..., 0].sum(axis=-1)
        return points[0] if len(points) == 1 else points[0] - points[1]

    def place(self, setting: int) -> np.ndarray:
        return self.data[setting, 0, ..., 1].mean(axis=-1)

    @property
    def base(self):
        return mean_interval(self.outcome(0), self.confidence)

    def table(self) -> pd.DataFrame:
        """A row per knob, the largest effect first. `matters`: a change of more than twice its standard error."""
        rows, base, place = [], self.outcome(0), self.place(0)
        for k, knob in enumerate(self.knobs):
            row = {"parameter": knob.label, "status": knob.status, "value": knob.value, "step": knob.step, "step_from_data": knob.stated}
            matters, size = False, 0.0
            for side, params, s in (("down", knob.down, 1 + 2 * k), ("up", knob.up, 2 + 2 * k)):
                if params:
                    d = self.outcome(s) - base
                    iv = mean_interval(d, self.confidence)
                    se = float(d.std(ddof=1)) / math.sqrt(d.size)
                    row.update({side: iv.value, f"{side}_low": iv.low, f"{side}_high": iv.high, f"{side}_place": float((self.place(s) - place).mean()),
                                f"{side}_races": int(np.count_nonzero(d))})
                    matters, size = matters or abs(iv.value) > 2 * se, max(size, abs(iv.value))
                else:
                    row.update({side: math.nan, f"{side}_low": math.nan, f"{side}_high": math.nan, f"{side}_place": math.nan, f"{side}_races": 0})
            rows.append(row | {"largest": size, "matters": bool(matters)})
        return pd.DataFrame(rows).sort_values(["largest", "parameter"], ascending=[False, True], kind="stable", ignore_index=True)


def analyse(arms: Sequence[Arm], steps: Steps, *, n_simulations: int, master_seed: int, workers: int, confidence: float,
            only: str | None = None, progress: Callable[[str], None] = lambda line: None) -> Sensitivity:
    """`arms`: the race, or a strategy's race and the one it is compared with. Knobs come from the first."""
    if len(arms) not in (1, 2) or n_simulations < 2:
        raise ConfigError("sensitivity needs one or two races and at least 2 simulations")
    knobs, skipped = find_knobs(*arms[0], steps)
    if only:
        knobs = [k for k in knobs if only in k.label]
    if not knobs:
        raise ConfigError("no parameter to move" + (f" with {only!r} in its name" if only else ""))
    settings = [()] + [side for k in knobs for side in (k.down, k.up)]
    ready = [[(t, (layers.with_overrides((*layers.overrides, *moved)) if moved else layers).resolve()) for t, layers in arms] for moved in settings]
    todo = [i for i, moved in enumerate(settings) if i == 0 or moved]
    chunk = max(1, min(100, n_simulations // 4))
    jobs = [(a, min(a + chunk, n_simulations), s, master_seed) for s in todo for a in range(0, n_simulations, chunk)]
    data = np.full((len(settings), len(arms), n_simulations, len(arms[0][0].primary_car_indices()), 2), np.nan)
    progress(f"{len(knobs)} parameters, {len(todo) * len(arms) * n_simulations:,} races")

    def collect(results) -> None:
        for (a, b, s, _), part in zip(jobs, results):
            data[s, :, a:b] = part

    if workers < 2:
        _init(ready)
        collect(map(_job, jobs))
    else:
        with mp.get_context("spawn").Pool(workers, initializer=_init, initargs=(ready,)) as pool:
            collect(pool.imap(_job, jobs))
    cars = tuple(arms[0][0].entries[i].driver_code for i in arms[0][0].primary_car_indices())
    return Sensitivity(tuple(knobs), skipped, cars, data, n_simulations, master_seed, confidence)
