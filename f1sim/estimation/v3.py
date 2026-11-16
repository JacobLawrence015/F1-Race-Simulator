"""Model v3 (Stage 5b; DECISIONS.md D-052): model v2 plus pit stops and a calibrated overtaking scale.

Pace, tyres, fuel and incidents are model v2's. On top, from the earlier non-holdout races read through
race k's own view:

- **Lane loss per circuit** (`estimation.pits`): the circuit's 2023-2025 lane time minus a bypass offset
  learned from 2026. The common plan is chosen with it, so the number of stops can change.
- **Stationary times** (`estimation.pits`):
  - `pit.stationary_s.<team>`: the median of a normal stop;
  - `pit.stationary_log_sd`: its spread;
  - `pit.delay_prob` and `pit.delay_s`: a rare delay;
  - `pit.queue_buffer_s`: the double-stack queue.
- **Overtaking** (`estimation.overtaking`): `overtake.p_max` = min(1, s x the user's circuit prior). The
  scale s matches simulated to real pass counts in the earlier races.

**Declared variants (D-045, before their results):**
- v3: everything above.
- v3b: v3 without the overtaking calibration (the user's priors as in v2).
- v3c: v3 without the stationary-time distribution and the queue (fixed team medians, as in v2).
"""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import numpy as np

from f1sim.config.layers import LayeredParameters, Settings, read_yaml
from f1sim.data.asof import DataView
from f1sim.errors import ConfigError
from f1sim.estimation.history import RaceFacts
from f1sim.estimation.incidents import IncidentFacts
from f1sim.estimation.overtaking import SCALES, PassFacts, fit_scale, observed_passes, simulated_passes
from f1sim.estimation.pits import PitEstimate, StopFacts, circuit_lane_time, estimate_pits, stop_facts
from f1sim.estimation.prerace import PreRace
from f1sim.estimation.v1 import V1Config, V1Inputs, _p, load_v1_config
from f1sim.estimation.v2 import V2Config, V2Inputs, build_inputs_v2
from f1sim.models.params import Layer, Origin, Param, Status

MODEL_V3_PATH = Path(__file__).resolve().parent.parent / "config" / "model_v3.yaml"

VARIANTS = {
    # name: (overtaking calibration, stationary distribution and queue). D-045: declared before results.
    "v3": (True, True),
    "v3b": (False, True),
    "v3c": (True, False),
}


@dataclass(frozen=True)
class V3Config:
    model_version: str
    assumed: dict
    priors: dict
    default_delays: tuple[float, ...]
    source: str

    def a(self, key: str) -> float:
        return float(self.assumed[key]["value"])

    def p(self, key: str) -> tuple[float, float]:
        return float(self.priors[key]["value"]), float(self.priors[key]["weight"])


def load_v3_config(path: Path | None = None) -> V3Config:
    path = Path(path or MODEL_V3_PATH)
    raw = read_yaml(path)
    try:
        cfg = V3Config(str(raw["model_version"]), dict(raw["assumed"]), dict(raw["priors"]),
                       tuple(float(x) for x in raw["default_delays"]), f"config:{path.name}")
        for key in ("stationary_cut_s", "team_weight_stops", "min_delays", "queue_buffer_s",
                    "pass_prior_weight_races", "calibration_simulations"):
            cfg.a(key)
        for key in ("stationary_median_s", "stationary_log_sd", "delay_prob", "bypass_offset_s"):
            cfg.p(key)
    except (KeyError, TypeError, ValueError) as exc:
        raise ConfigError(f"{path.name}: malformed ({exc})") from None
    return cfg


class StopFactsCache:
    """Stop facts computed once per backtest, through the view of the first race that needs them."""

    def __init__(self) -> None:
        self._facts: dict[str, StopFacts] = {}

    def get(self, view: DataView, event_id: str) -> StopFacts:
        if event_id not in self._facts:
            self._facts[event_id] = stop_facts(view, event_id)
        return self._facts[event_id]


def _with_p_max(layers: LayeredParameters, value: float, evidence: str, source: str) -> LayeredParameters:
    old = next(p for p in layers.estimated if p.name == "overtake.p_max")
    new = dataclasses.replace(old, value=round(float(value), 5), status=Status.ESTIMATED, origin=Origin.DERIVED,
                              source=source, evidence=evidence)
    return dataclasses.replace(layers, estimated=tuple(new if p.name == "overtake.p_max" else p for p in layers.estimated))


def prior_p_max(inputs: V1Inputs) -> float:
    return float(next(p for p in inputs.layers.estimated if p.name == "overtake.p_max").value)


def pass_facts(view: DataView, event_id: str, inputs: V1Inputs, *, seed: int, n: int, workers: int) -> PassFacts:
    """Real passes in race `event_id`, and the mean simulated passes at each scale (common seeds)."""
    from f1sim.experiments.runner import RunSpec, map_simulations

    base = prior_p_max(inputs)
    specs = []
    for s in SCALES:
        layers = _with_p_max(inputs.layers, min(1.0, s * base), f"calibration scale {s}", "calibration")
        specs.append(RunSpec(inputs.template, layers.resolve(), seed, n, True))
    counts = map_simulations(specs, simulated_passes, workers=workers)
    return PassFacts(event_id, observed_passes(view, event_id), {s: float(np.mean(c)) for s, c in zip(SCALES, counts)})


class PassFactsCache:
    """Pass facts per earlier race, computed once per backtest. `inputs_for(event_id)` builds that race's
    model v2 inputs from its own race-start view."""

    def __init__(self, inputs_for: Callable[[str], V1Inputs], seed_for: Callable[[str], int], n: int,
                 workers: int) -> None:
        self.inputs_for, self.seed_for, self.n, self.workers = inputs_for, seed_for, n, workers
        self._facts: dict[str, PassFacts] = {}

    def get(self, view: DataView, event_id: str) -> PassFacts:
        if event_id not in self._facts:
            self._facts[event_id] = pass_facts(view, event_id, self.inputs_for(event_id), seed=self.seed_for(event_id),
                                               n=self.n, workers=self.workers)
        return self._facts[event_id]


@dataclass(frozen=True)
class V3Inputs(V2Inputs):
    pits: PitEstimate | None = None
    pass_scale: float = 1.0
    pass_ratio: float = float("nan")


def pit_params(est: PitEstimate, cfg: V3Config, teams: list[str], snap: str, src: str, *,
               distribution: bool) -> list[Param]:
    status = Status.ESTIMATED if est.stops else Status.ASSUMED
    E = Layer.ESTIMATED
    out = [_p("pit.lane_loss_s", round(est.lane_loss_s, 3), "s", status, Origin.DERIVED, E, src, est.lane_how,
              snap=snap)]
    for t in teams:
        median, n = est.stationary_by_team[t]
        out.append(_p(f"pit.stationary_s.{t}", round(median, 3), "s", status, Origin.DERIVED, E, src,
                      f"median of {n} normal green-flag stop(s), shrunk toward the field", n=n, snap=snap))
    if distribution:
        out += [
            _p("pit.stationary_log_sd", round(est.log_sd, 4), "log s", status, Origin.DERIVED, E, src,
               "pooled spread of normal stops around the team median", n=est.stops, snap=snap),
            _p("pit.delay_prob", round(est.delay_prob, 4), "probability", status, Origin.DERIVED, E, src,
               f"share of green-flag stops over {cfg.a('stationary_cut_s')} s, with a beta prior", n=est.stops, snap=snap),
            _p("pit.delay_s", est.delays_s, "s", status, Origin.DERIVED, E, src,
               "excess over the team median of earlier delayed stops, drawn uniformly", snap=snap),
            _p("pit.queue_buffer_s", cfg.a("queue_buffer_s"), "s", Status.ASSUMED, Origin.DEFAULT, Layer.DEFAULT,
               f"{cfg.source}#queue_buffer_s", cfg.assumed["queue_buffer_s"]["why"]),
        ]
    return out


def build_inputs_v3(view: DataView, pre: PreRace, settings: Settings, history: list[RaceFacts],
                    incident_history: list[IncidentFacts], stop_history: list[StopFacts], passes: list[PassFacts], *,
                    config_v1: V1Config | None = None, config_v2: V2Config | None = None,
                    config: V3Config | None = None, variant: str = "v3") -> V3Inputs:
    if variant not in VARIANTS:
        raise ConfigError(f"unknown model v3 variant {variant!r} (known: {', '.join(VARIANTS)})")
    calibrate, distribution = VARIANTS[variant]
    cfg = config or load_v3_config()
    cfg1 = config_v1 or load_v1_config()
    teams = sorted(set(pre.team_ids))
    lane_time, lane_stops = circuit_lane_time(view, pre.event_id)
    est = estimate_pits(stop_history, teams, cfg, lane_time, lane_stops, cfg1.a("pit_lane_loss_s"))
    # the common plan is chosen with this lane loss
    assumed = {**cfg1.assumed, "pit_lane_loss_s": {**cfg1.assumed["pit_lane_loss_s"], "value": est.lane_loss_s}}
    base = build_inputs_v2(view, pre, settings, history, incident_history, config_v1=dataclasses.replace(cfg1, assumed=assumed),
                           config=config_v2, variant="v2")
    snap = view.snapshot_id
    src = f"model {variant} from {len(stop_history)} earlier race(s), snapshot {snap} and the 2023-2025 OpenF1 pit history"
    new = pit_params(est, cfg, teams, snap, src, distribution=distribution)
    names = {p.name for p in new}
    layers = LayeredParameters(
        tuple(p for p in base.layers.defaults if p.name not in names) + tuple(p for p in new if p.layer == Layer.DEFAULT),
        tuple(p for p in base.layers.estimated if p.name not in names) + tuple(p for p in new if p.layer == Layer.ESTIMATED),
        base.layers.overrides,
    )
    scale, ratio = 1.0, float("nan")
    notes = list(base.notes)
    if calibrate:
        scale, ratio = fit_scale(passes, cfg.a("pass_prior_weight_races"))
        prior = prior_p_max(base)
        layers = _with_p_max(layers, min(1.0, scale * prior),
                             f"user prior {prior} x scale {scale:.3f}, matching simulated to real passes in "
                             f"{len(passes)} earlier race(s) (simulated / real at scale 1: {ratio:.2f})",
                             f"model {variant}, calibration over {len(passes)} earlier race(s)")
        notes.append(f"{variant}: overtaking scale {scale:.3f} from {len(passes)} race(s)")
    notes.append(f"{variant}: lane loss {est.lane_loss_s:.2f} s ({est.lane_how}); stationary log sd {est.log_sd:.3f}, "
                 f"delay {est.delay_prob:.3f}" + ("" if distribution else " (not used)"))
    return V3Inputs(base.template, layers, base.regulations, tuple(notes), base.prediction, base.incidents, est,
                    scale, ratio)
