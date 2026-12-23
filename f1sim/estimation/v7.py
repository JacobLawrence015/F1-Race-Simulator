"""Model v7 (DECISIONS.md D-062): model v5b with another distribution for the pace errors.

Models v1 to v6 draw each team's and driver's pace error from a normal whose sd is the root mean square of the
same prediction's errors in earlier races. Those errors have fat tails, so a few large misses widen the forecast of
every car. Here only that distribution changes; the point estimates are model v5b's (MATHS.md 1.5).

**Declared variants (D-045), before their results:**
- v7: Student-t with 4 degrees of freedom; one scale for the teams, one for the drivers.
- v7b: v7 with separate scales for the faster and the slower half of the teams by predicted pace.
- v7c: a normal with a robust sd, 1.4826 x the median absolute error.

**v7b is the current model**: the lowest RPS of the three, and your choice at the Stage 8a checkpoint (D-064).
- v7d: v7b's spread on model v5, whose engine also uses the plan-choice tyre costs. Not a forecast candidate: it builds
  the second of the two races strategies are scored in (`strategy/environment.py`).
"""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from f1sim.config.layers import LayeredParameters, read_yaml
from f1sim.errors import ConfigError
from f1sim.estimation.history import RaceFacts
from f1sim.estimation.v1 import V1Config, deltas, pace_corrections
from f1sim.estimation.v5 import V5Inputs
from f1sim.models.params import Uncertainty

MODEL_V7_PATH = Path(__file__).resolve().parent.parent / "config" / "model_v7.yaml"
DF = 4                                     # degrees of freedom; `t4` in models/params.py
VARIANTS = {
    # name: (distribution, separate scales by half of the field). D-045: declared before their results.
    "v7": ("t4", False),
    "v7b": ("t4", True),
    "v7c": ("normal", False),
    "v7d": ("t4", True),
}
BASE = {"v7": "v5b", "v7b": "v5b", "v7c": "v5b", "v7d": "v5"}      # the model whose spread is changed


@dataclass(frozen=True)
class V7Config:
    model_version: str
    assumed: dict
    source: str

    def a(self, key: str) -> float:
        return float(self.assumed[key]["value"])


def load_v7_config(path: Path | None = None) -> V7Config:
    path = Path(path or MODEL_V7_PATH)
    raw = read_yaml(path)
    try:
        cfg = V7Config(str(raw["model_version"]), dict(raw["assumed"]), f"config:{path.name}")
        cfg.a("group_weight")
    except (KeyError, TypeError, ValueError) as exc:
        raise ConfigError(f"{path.name}: malformed ({exc})") from None
    return cfg


@dataclass(frozen=True)
class PaceErrors:
    """Walk-forward errors of the pace prediction (fractions of the lap), and whether each belongs to a team in the
    faster half of its race by predicted pace."""

    team: np.ndarray
    team_front: np.ndarray
    driver: np.ndarray
    driver_front: np.ndarray


def faster_half(pace: dict[str, float]) -> set[str]:
    """The faster half of the teams by predicted pace; the middle one of an odd number belongs to it."""
    order = sorted(pace, key=lambda g: (pace[g], g))
    return set(order[:(len(order) + 1) // 2])


def pace_errors(history: list[RaceFacts]) -> PaceErrors:
    """Each earlier race predicted from the races before it, as `v1.pace_sd` does."""
    t, tf, d, df = [], [], [], []
    for j, f in enumerate(history):
        ct, cd = pace_corrections(history[:j])
        dt, dd = deltas(f)
        qt, _ = f.quali_fractions()
        front = faster_half({g: qt[g] + ct.get(g, 0.0) for g in dt})
        for g, v in dt.items():
            t.append(v - ct.get(g, 0.0))
            tf.append(g in front)
        for who, v in dd.items():
            d.append(v - cd.get(who, 0.0))
            df.append(f.driver_team[who] in front)
    return PaceErrors(np.array(t, dtype=float), np.array(tf, dtype=bool), np.array(d, dtype=float), np.array(df, dtype=bool))


def t_scale(errors: np.ndarray, prior: float, weight: float) -> float:
    """Scale of a Student-t with 4 degrees of freedom around 0, by EM, with a prior scale worth `weight` errors."""
    e2 = np.square(np.asarray(errors, dtype=float))
    s2 = (float(np.median(e2)) * len(e2) + weight * prior * prior) / (len(e2) + weight) if len(e2) else prior * prior
    if s2 <= 0:
        return 0.0
    for _ in range(500):
        w = (DF + 1.0) / (DF + e2 / s2)
        new = (float(np.sum(w * e2)) + weight * prior * prior) / (len(e2) + weight)
        if abs(new - s2) <= 1e-12 * s2:
            break
        s2 = new
    return float(np.sqrt(new))


def robust_sd(errors: np.ndarray, prior: float, weight: float) -> float:
    """1.4826 x the median absolute error, pooled with the prior as `v1.pace_sd` pools the mean square."""
    n = len(errors)
    s = 1.4826 * float(np.median(np.abs(errors))) if n else 0.0
    return float(np.sqrt((n * s * s + weight * prior * prior) / (n + weight)))


def scales(errors: np.ndarray, front: np.ndarray, prior: tuple[float, float], variant: str, group_weight: float) -> tuple[float, float]:
    """(faster half, slower half) scale of one kind of error, as fractions of the lap."""
    kind, split = VARIANTS[variant]
    sd0, w = prior
    if kind == "normal":
        s = robust_sd(errors, sd0, w)
        return s, s
    s = t_scale(errors, sd0 / np.sqrt(2.0), w)               # a t with 4 degrees of freedom has sd = scale x sqrt(2)
    if not split:
        return s, s
    return t_scale(errors[front], s, group_weight), t_scale(errors[~front], s, group_weight)


def with_pace_errors(base: V5Inputs, history: list[RaceFacts], *, config_v1: V1Config, config: V7Config, variant: str) -> V5Inputs:
    """The inputs of the base model (`BASE`) with the pace uncertainties of `variant`."""
    if variant not in VARIANTS:
        raise ConfigError(f"unknown model v7 variant {variant!r} (known: {', '.join(VARIANTS)})")
    kind, split = VARIANTS[variant]
    e, w = pace_errors(history), config.a("group_weight")
    team = scales(e.team, e.team_front, config_v1.p("team_pace_sd_frac"), variant, w)
    driver = scales(e.driver, e.driver_front, config_v1.p("driver_pace_sd_frac"), variant, w)
    by_name = {p.name: p for p in base.layers.estimated}
    cars, drivers = "pace.car_offset_s.", "pace.driver_offset_s."
    front = faster_half({n[len(cars):]: float(p.value) for n, p in by_name.items() if n.startswith(cars)})
    team_of = {x.driver_id: x.team_id for x in base.template.entries}
    ref = base.prediction.ref_lap0_s
    shape = "Student-t with 4 degrees of freedom, scale" if kind == "t4" else "normal, robust sd"

    def changed(p):
        if p.name.startswith(cars):
            half, pair, n = p.name[len(cars):] in front, team, len(e.team)
        elif p.name.startswith(drivers):
            half, pair, n = team_of[p.name[len(drivers):]] in front, driver, len(e.driver)
        else:
            return p
        note = f"{variant}: {shape} from {n} walk-forward errors" + (f", {'faster' if half else 'slower'} half of the teams" if split else "")
        return dataclasses.replace(p, uncertainty=Uncertainty(kind, sd=round(pair[0 if half else 1] * ref, 4)),
                                   evidence=f"{p.evidence.split('; sd from')[0]}; {note}")

    layers = LayeredParameters(base.layers.defaults, tuple(changed(p) for p in base.layers.estimated), base.layers.overrides)
    text = " / ".join(f"{100 * s:.3f}%" for s in ((team[0], driver[0]) if not split else (*team, *driver)))
    note = f"{variant}: pace errors {shape} " + ("(team / driver) " if not split else "(team faster / slower half / driver faster / slower half) ") + text
    return dataclasses.replace(base, layers=layers, notes=(*base.notes, note))
