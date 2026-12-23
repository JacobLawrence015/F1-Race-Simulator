"""Model v5 (DECISIONS.md D-054; RISKS.md R-26): model v2 with tyre costs fitted to the plans teams chose.

Pace, fuel, pit stationary times and incidents are model v2's. From the earlier non-holdout races, read
through race k's own view (`estimation.tyre_choice`, MATHS.md 14):

- **Tyre costs.** Compound offsets and linear wear, a preference for the starting compound, a value per stop
  of track position, a choice temperature and the spread of wear severity between races, fitted to the real
  plans by maximum a posteriori. The tyre values' priors are centred on the lap-time fit's pooled values
  (model v1, linear curve).
- **Lane loss** at race k: the circuit's 2023-2025 pit-lane time (D-051) minus the offset b of the fit (as
  model v3 has it). Without circuit history, the earlier 2026 races' median pit-lane time.
- **The common plan:** the cheapest plan under the fitted costs, with the start preference and the stop
  premium (what teams choose by), at median severity and with no neutralisation.

**Declared variants (D-045, before their results):**
- v5: the fitted offsets and wear also replace v2's tyre values in the engine.
- v5b: the engine keeps v2's lap-time tyre values; the fitted costs only choose the plan.
- v5c: v5, with each car drawing its plan per simulation from the fitted choice model (mixed over the
  severity), and model v4's contingency rules.

All three use the lane loss above, in the engine and in the plan.

**v5b was the current model** until v7b, which builds on it (D-054, D-064): it forecasts the same as v5, which wins the declared tie-break by an RPS
margin of 0.000001, and keeps v2's lap-time accuracy. Your choice at the checkpoint.
"""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from f1sim.config.layers import LayeredParameters, Settings, read_yaml
from f1sim.data.asof import DataView
from f1sim.errors import ConfigError
from f1sim.estimation.history import RaceFacts, usable
from f1sim.estimation.incidents import IncidentFacts
from f1sim.estimation.pits import circuit_lane_time
from f1sim.estimation.prerace import PreRace
from f1sim.estimation.strategy import encode
from f1sim.estimation.tyre_choice import (PARAMS, ChoiceFit, ChoicePrior, NeutralCosts, PlanChoices,
                                          cached_plan_set, fit_choice, plan_choices, plan_costs, plan_probabilities)
from f1sim.estimation.v1 import ROLES, V1Config, _p, deg_curves, load_v1_config, role_offsets
from f1sim.estimation.v2 import V2Config, V2Inputs, build_inputs_v2, load_v2_config
from f1sim.estimation.v4 import V4Config, load_v4_config, policy_params
from f1sim.models.params import Layer, Origin, Param, Status
from f1sim.models.template import StintSpec, StrategySpec

MODEL_V5_PATH = Path(__file__).resolve().parent.parent / "config" / "model_v5.yaml"

VARIANTS = {
    # name: (fitted tyre values in the engine, plans drawn per car with v4's contingency rules).
    # D-045: declared before their results.
    "v5": (True, False),
    "v5b": (False, False),
    "v5c": (True, True),
}


@dataclass(frozen=True)
class V5Config:
    model_version: str
    priors: dict
    assumed: dict
    source: str

    def a(self, key: str) -> float:
        return float(self.assumed[key]["value"])

    def p(self, key: str) -> float:
        return float(self.priors[key]["value"])

    @property
    def lane_offset_prior(self) -> tuple[float, float]:
        return float(self.priors["lane_offset_s"]["value"]), float(self.priors["lane_offset_s"]["weight"])


def load_v5_config(path: Path | None = None) -> V5Config:
    path = Path(path or MODEL_V5_PATH)
    raw = read_yaml(path)
    try:
        cfg = V5Config(str(raw["model_version"]), dict(raw["priors"]), dict(raw["assumed"]), f"config:{path.name}")
        for key in ("offset_sd_frac", "wear_sd_frac", "start_sd_s", "stop_premium_sd_s", "severity_sd_log"):
            if cfg.p(key) <= 0:
                raise ValueError(f"{key} must be positive")
        float(cfg.priors["severity_sd_log"]["log_sd"])
        for key in ("temperature0_s", "menu_mass", "menu_max_plans"):
            cfg.a(key)
        cfg.lane_offset_prior
    except (KeyError, TypeError, ValueError) as exc:
        raise ConfigError(f"{path.name}: malformed ({exc})") from None
    return cfg


def neutral_costs(cfg2: V2Config) -> NeutralCosts:
    """A neutralised stop's saving as the engine has it: (lap ratio - 1) x the bypass time."""
    return NeutralCosts(cfg2.a("pit_bypass_s"), cfg2.p("sc_ratio")[0], cfg2.p("vsc_ratio")[0])


class ChoiceFactsCache:
    """Real plans per earlier race, computed once per backtest."""

    def __init__(self, neutral: NeutralCosts, min_stint: int, max_stops: int) -> None:
        self.neutral, self.min_stint, self.max_stops = neutral, min_stint, max_stops
        self._facts: dict[str, PlanChoices] = {}

    def get(self, view: DataView, event_id: str) -> PlanChoices:
        if event_id not in self._facts:
            self._facts[event_id] = plan_choices(view, event_id, self.neutral, min_stint=self.min_stint,
                                                 max_stops=self.max_stops)
        return self._facts[event_id]


def choice_prior(history: list[RaceFacts], cfg1: V1Config, cfg: V5Config) -> ChoicePrior:
    """Priors of the plan-choice fit; the tyre values' are centred on the lap-time fit's (linear curve)."""
    h = usable(history)
    off, _ = role_offsets(h, cfg1.p("compound_step_frac"))
    curves, field, _ = deg_curves(h, "linear", cfg1.p("deg_frac_per_lap"))
    mean = {"offset.MEDIUM": off["MEDIUM"], "offset.SOFT": off["SOFT"],
            **{f"wear.{r}": float(curves.get(r, field)[0]) for r in ROLES},
            "start.MEDIUM": 0.0, "start.SOFT": 0.0, "log_temperature": float(np.log(cfg.a("temperature0_s"))),
            "log_severity_sd": float(np.log(cfg.p("severity_sd_log"))), "stop_premium": 0.0}
    so, sw = cfg.p("offset_sd_frac"), cfg.p("wear_sd_frac")
    sd = {"offset.MEDIUM": so, "offset.SOFT": so, "wear.HARD": sw, "wear.MEDIUM": sw, "wear.SOFT": sw,
          "start.MEDIUM": cfg.p("start_sd_s"), "start.SOFT": cfg.p("start_sd_s"),
          "log_severity_sd": float(cfg.priors["severity_sd_log"]["log_sd"]), "stop_premium": cfg.p("stop_premium_sd_s")}
    return ChoicePrior(mean, sd)


@dataclass(frozen=True)
class V5Inputs(V2Inputs):
    fit: ChoiceFit | None = None
    lane_loss_s: float = float("nan")
    green_stop_loss_s: float = float("nan")
    menu_plans: int = 0
    menu_mass: float = float("nan")


def lane_loss(view: DataView, pre: PreRace, choice_history: list[PlanChoices], offset_s: float,
              fallback_s: float) -> tuple[float, str]:
    lane, n = circuit_lane_time(view, pre.event_id)
    if lane is not None:
        return float(lane - offset_s), f"2023-2025 pit-lane time {lane:.2f} s ({n} stops) minus offset {offset_s:.2f} s"
    lanes = [c.lane_s for c in choice_history if np.isfinite(c.lane_s)]
    if lanes:
        med = float(np.median(lanes))
        return med - offset_s, (f"no circuit history: median 2026 pit-lane time {med:.2f} s over {len(lanes)} earlier "
                                f"race(s) minus offset {offset_s:.2f} s")
    return float(fallback_s), "no pit-lane times: the assumed v1 lane loss"


def _replace(layers: LayeredParameters, new: list[Param]) -> LayeredParameters:
    names = {p.name for p in new}
    return LayeredParameters(
        tuple(p for p in layers.defaults if p.name not in names) + tuple(p for p in new if p.layer == Layer.DEFAULT),
        tuple(p for p in layers.estimated if p.name not in names) + tuple(p for p in new if p.layer == Layer.ESTIMATED),
        layers.overrides,
    )


def build_inputs_v5(view: DataView, pre: PreRace, settings: Settings, history: list[RaceFacts],
                    incident_history: list[IncidentFacts], choice_history: list[PlanChoices], *,
                    config_v1: V1Config | None = None, config_v2: V2Config | None = None,
                    config: V5Config | None = None, config_v4: V4Config | None = None,
                    variant: str = "v5") -> V5Inputs:
    if variant not in VARIANTS:
        raise ConfigError(f"unknown model v5 variant {variant!r} (known: {', '.join(VARIANTS)})")
    engine_tyres, drawn = VARIANTS[variant]
    cfg = config or load_v5_config()
    cfg1 = config_v1 or load_v1_config()
    cfg2 = config_v2 or load_v2_config()
    base = build_inputs_v2(view, pre, settings, history, incident_history, config_v1=cfg1, config=cfg2, variant="v2")
    snap = view.snapshot_id
    E = Layer.ESTIMATED

    prior = choice_prior(history, cfg1, cfg)
    fit = fit_choice(choice_history, prior, min_stint=cfg1.min_stint_laps,
                     max_stops=cfg1.max_stops, offset_prior=cfg.lane_offset_prior, free=PARAMS)
    values = base.layers.resolve().to_engine_values(None)
    stationary = float(np.median([float(values[n]) for n in values.names() if n.startswith("pit.stationary_s.")]))
    loss, how = lane_loss(view, pre, choice_history, fit.lane_offset_s, cfg1.a("pit_lane_loss_s"))
    green = loss + stationary
    mu = base.prediction.ref_lap0_s
    ps = cached_plan_set(pre.n_laps, min_stint=cfg1.min_stint_laps, max_stops=cfg1.max_stops)
    by_lap = np.full(pre.n_laps + 1, green)
    best = ps.plan(int(np.argmin(plan_costs(ps, fit, mu, by_lap))))

    src = f"model {variant}: plan-choice fit to {fit.cars} real plan(s) in {fit.races} earlier race(s), snapshot {snap}"
    status = Status.ESTIMATED if fit.cars else Status.ASSUMED
    new = [_p("pit.lane_loss_s", round(loss, 3), "s", status, Origin.DERIVED, E,
              f"{src} and the 2023-2025 OpenF1 pit history", how, snap=snap)]
    prediction = dataclasses.replace(base.prediction, plan=best)
    if engine_tyres:
        offset = {"HARD": 0.0, "MEDIUM": fit.values["offset.MEDIUM"] * mu, "SOFT": fit.values["offset.SOFT"] * mu}
        coefs = {r: (fit.values[f"wear.{r}"] * mu,) for r in ROLES}
        for r in ROLES:
            new += [
                _p(f"tyre.{r}.offset_s", round(offset[r], 4), "s", status, Origin.DERIVED, E, src,
                   f"{r} against HARD: lap-time fit {prior.mean.get('offset.' + r, 0.0) * mu:+.3f} s, moved by the "
                   "plans teams chose" if r != "HARD" else "reference", snap=snap),
                _p(f"tyre.{r}.deg_form", "linear", "form", status, Origin.DERIVED, E, src,
                   "linear wear, as the plan-choice fit has it", snap=snap),
                _p(f"tyre.{r}.deg_coefs", (round(coefs[r][0], 6),), "s", status, Origin.DERIVED, E, src,
                   f"{r} wear per lap of age at median severity, from the plans teams chose", n=fit.cars, snap=snap),
            ]
        prediction = dataclasses.replace(prediction, offset_s=offset, form="linear", coefs_s=coefs)
    defaults, estimated = list(base.layers.defaults), list(base.layers.estimated)
    layers = _replace(LayeredParameters(tuple(defaults), tuple(estimated), base.layers.overrides), new)

    notes = list(base.notes)
    v = fit.values
    notes.append(
        f"{variant}: tyre costs from {fit.cars} real plan(s) in {fit.races} race(s): offsets MEDIUM "
        f"{v['offset.MEDIUM'] * mu:+.3f} s, SOFT {v['offset.SOFT'] * mu:+.3f} s; wear HARD {v['wear.HARD'] * mu:.4f}, "
        f"MEDIUM {v['wear.MEDIUM'] * mu:.4f}, SOFT {v['wear.SOFT'] * mu:.4f} s per lap; start preference MEDIUM "
        f"{v['start.MEDIUM']:+.1f} s, SOFT {v['start.SOFT']:+.1f} s; stop premium {v['stop_premium']:.1f} s; "
        f"T {fit.temperature_s:.2f} s; severity sd {fit.severity_sd:.3f}; lane offset {fit.lane_offset_s:.2f} s"
        + ("" if fit.converged else " (fit did not converge)"))
    notes.append(f"{variant}: plan {encode(best)}; stop loss {green:.2f} s ({how}; stationary {stationary:.2f} s)")

    size, mass = 0, float("nan")
    if drawn:
        cfg4 = config_v4 or load_v4_config()
        p = plan_probabilities(ps, fit, mu, by_lap)
        order = np.argsort(-p, kind="stable")
        cum = np.cumsum(p[order])
        k = int(min(np.searchsorted(cum, cfg.a("menu_mass")) + 1, cfg.a("menu_max_plans"), len(order)))
        keep = order[:k]
        mass = float(p[keep].sum())
        texts = tuple(encode(ps.plan(int(i))) for i in keep)
        weights = tuple(round(float(x), 7) for x in p[keep] / mass)
        size = len(texts)
        menu_src = f"{src}; the choice model mixed over the severity"
        layers = _replace(layers, [
            _p("strategy.menu", texts, "plans", status, Origin.DERIVED, E, menu_src,
               f"the {size} most likely plans, {mass:.3f} of the probability", snap=snap),
            _p("strategy.menu_weight", weights, "probability", status, Origin.DERIVED, E, menu_src,
               "P(plan) proportional to exp(-cost / T), renormalised over the menu", n=fit.cars, snap=snap),
        ] + policy_params(cfg4, cfg1))
        mean_stops = float(p @ ps.stops)
        notes.append(f"{variant}: {size} plans drawn per car ({mass:.3f} of the probability); expected stops "
                     f"{mean_stops:.2f}; with model v4's contingency rules")

    stints = tuple(StintSpec(r, end) for r, end in best)
    plan_id = f"{variant}-" + "-".join(r.lower() for r, _ in best)
    template = dataclasses.replace(base.template, strategies=tuple(
        StrategySpec(s.car_id, plan_id, s.start_tyre_age_laps, stints) for s in base.template.strategies))
    return V5Inputs(template, layers, base.regulations, tuple(notes), prediction, base.incidents, fit, loss, green,
                    size, mass)
