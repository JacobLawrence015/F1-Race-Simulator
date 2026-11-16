"""Model v4 (Stage 5c; DECISIONS.md D-053): model v2 plus strategy policies and plans that differ between cars.

Pace, tyres, fuel, pit stops and incidents are model v2's. On top:

- **Contingency rules** (`policy.*`, `models.race.PolicyConfig`), with assumed values (`config/model_v4.yaml`):
  - a cheap stop under a Safety Car;
  - a stop under a VSC when it is due soon;
  - a late stop for softs under a late Safety Car;
  - a free tyre change at a red flag.
- **Plan menu** (`strategy.*`, `estimation.strategy`): the model's best plan, with stop laps spread as real
  2026 first stops were, plus the best plan with the other number of stops at the rate real cars made one.
  Each car draws one per simulation. Both are fitted walk-forward.

**Declared variants (D-045, before their results):**
- v4: both.
- v4b: v4 without the plan menu (every car on v2's common plan).
- v4c: v4 without the contingency rules (plans followed exactly).

The template's strategy is still the best plan, as in v1; with the menu, it only sets the starting tyre age.
The primary team's cars draw like every other car. Fixing them to a chosen strategy is Stage 6.
"""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from f1sim.config.layers import LayeredParameters, Settings, read_yaml
from f1sim.data.asof import DataView
from f1sim.errors import ConfigError
from f1sim.estimation.history import RaceFacts
from f1sim.estimation.incidents import IncidentFacts
from f1sim.estimation.prerace import PreRace
from f1sim.estimation.strategy import StopFacts, build_menu, encode, enumerate_plans, estimate_variation, stop_facts
from f1sim.estimation.v1 import ROLES, V1Config, V1Inputs, _p, load_v1_config
from f1sim.estimation.v2 import V2Config, V2Inputs, build_inputs_v2
from f1sim.models.params import Layer, Origin, Param, Status
from f1sim.models.tyre_curves import curve_value

MODEL_V4_PATH = Path(__file__).resolve().parent.parent / "config" / "model_v4.yaml"

VARIANTS = {
    # name: (plan menu, contingency rules). D-045: declared before their results.
    "v4": (True, True),
    "v4b": (False, True),
    "v4c": (True, False),
}


@dataclass(frozen=True)
class V4Config:
    model_version: str
    assumed: dict
    priors: dict
    source: str

    def a(self, key: str):
        return self.assumed[key]["value"]

    def p(self, key: str) -> tuple[float, float]:
        return float(self.priors[key]["value"]), float(self.priors[key]["weight"])


def load_v4_config(path: Path | None = None) -> V4Config:
    path = Path(path or MODEL_V4_PATH)
    raw = read_yaml(path)
    try:
        cfg = V4Config(str(raw["model_version"]), dict(raw["assumed"]), dict(raw["priors"]), f"config:{path.name}")
        for key in ("sc_min_stint_laps", "vsc_window_laps", "late_laps_left", "late_min_age", "late_compound",
                    "red_flag_change", "min_weight"):
            cfg.a(key)
        cfg.p("stop_spread_frac")
        cfg.p("other_stops_prob")
    except (KeyError, TypeError, ValueError) as exc:
        raise ConfigError(f"{path.name}: malformed ({exc})") from None
    if str(cfg.a("late_compound")) not in ROLES:
        raise ConfigError(f"{path.name}: late_compound must be one of {', '.join(ROLES)}")
    return cfg


def plan_model(inputs: V1Inputs) -> tuple[dict[str, float], str, dict[str, tuple[float, ...]], float]:
    """(role offsets, curve form, role coefficients, stop loss) of a race's pre-race model, as v1 plans with."""
    pred = inputs.prediction
    values = inputs.layers.resolve().to_engine_values(None)
    lane = float(values["pit.lane_loss_s"])
    stationary = [float(values[n]) for n in values.names() if n.startswith("pit.stationary_s.")]
    return dict(pred.offset_s), pred.form, dict(pred.coefs_s), lane + float(np.median(stationary))


class StrategyFactsCache:
    """Stop facts per earlier race, computed once per backtest."""

    def __init__(self) -> None:
        self._facts: dict[str, StopFacts] = {}

    def get(self, view: DataView, event_id: str) -> StopFacts:
        if event_id not in self._facts:
            self._facts[event_id] = stop_facts(view, event_id)
        return self._facts[event_id]


@dataclass(frozen=True)
class V4Inputs(V2Inputs):
    stop_spread_frac: float = float("nan")
    other_stops_prob: float = float("nan")
    menu_plans: int = 0


def policy_params(cfg: V4Config, cfg1: V1Config) -> list[Param]:
    D = Layer.DEFAULT
    out = [_p("policy.min_stint_laps", int(cfg1.min_stint_laps), "laps", Status.ASSUMED, Origin.DEFAULT, D,
              f"{cfg1.source}#strategy", "later planned stops keep stints at least this long after an early stop")]
    units = {"sc_min_stint_laps": "laps", "vsc_window_laps": "laps", "late_laps_left": "laps", "late_min_age": "laps",
             "late_compound": "role", "red_flag_change": "flag"}
    for key, unit in units.items():
        value = cfg.a(key)
        value = bool(value) if unit == "flag" else str(value) if unit == "role" else int(value)
        out.append(_p(f"policy.{key}", value, unit, Status.ASSUMED, Origin.DEFAULT, D, f"{cfg.source}#{key}",
                      cfg.assumed[key]["why"]))
    return out


def build_inputs_v4(view: DataView, pre: PreRace, settings: Settings, history: list[RaceFacts],
                    incident_history: list[IncidentFacts], strategy_history: list[StopFacts], *,
                    config_v1: V1Config | None = None, config_v2: V2Config | None = None,
                    config: V4Config | None = None, variant: str = "v4") -> V4Inputs:
    if variant not in VARIANTS:
        raise ConfigError(f"unknown model v4 variant {variant!r} (known: {', '.join(VARIANTS)})")
    use_menu, use_policy = VARIANTS[variant]
    cfg = config or load_v4_config()
    cfg1 = config_v1 or load_v1_config()
    base = build_inputs_v2(view, pre, settings, history, incident_history, config_v1=cfg1, config=config_v2,
                           variant="v2")
    snap = view.snapshot_id
    defaults, estimated = list(base.layers.defaults), list(base.layers.estimated)
    notes = list(base.notes)
    spread = other = float("nan")
    size = 0
    if use_menu:
        offset, form, coefs, loss = plan_model(base)
        ages = np.arange(pre.n_laps + 41, dtype=float)
        curve_s = {r: curve_value(ages, form, coefs[r]) for r in ROLES}
        plans = enumerate_plans(pre.n_laps, ROLES, offset, curve_s, loss, min_stint=cfg1.min_stint_laps,
                                max_stops=cfg1.max_stops)
        spread, other, n_first, n_cars = estimate_variation(strategy_history, cfg.p("stop_spread_frac"),
                                                           cfg.p("other_stops_prob"))
        texts, weights, best, alt = build_menu(plans, pre.n_laps, spread, other, min_stint=cfg1.min_stint_laps,
                                               min_weight=float(cfg.a("min_weight")))
        size = len(texts)
        src = f"model {variant} from {len(strategy_history)} earlier race(s), snapshot {snap}"
        status = Status.ESTIMATED if n_cars else Status.ASSUMED
        E = Layer.ESTIMATED
        alt_text = encode(alt) if alt else "none"
        estimated += [
            _p("strategy.menu", texts, "plans", Status.ESTIMATED, Origin.DERIVED, E, src,
               f"base plan {encode(best)} and alternative {alt_text}, stop laps spread {spread:.3f} of race "
               f"distance; the other stop count with probability {other:.3f}", snap=snap),
            _p("strategy.menu_weight", weights, "probability", status, Origin.DERIVED, E, src,
               f"spread from {n_first} real first stops, other-count rate from {n_cars} real cars", n=n_cars, snap=snap),
        ]
        notes.append(f"{variant}: base plan {encode(best)}, alternative {alt_text}; stop-lap spread {spread:.3f} "
                     f"({n_first} first stops), other stop count {other:.3f} ({n_cars} cars); {size} plans")
    if use_policy:
        defaults += policy_params(cfg, cfg1)
    layers = LayeredParameters(tuple(defaults), tuple(estimated), base.layers.overrides)
    return V4Inputs(base.template, layers, base.regulations, tuple(notes), base.prediction, base.incidents,
                    spread, other, size)
