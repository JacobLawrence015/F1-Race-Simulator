"""Model v2 (Stage 5a; DECISIONS.md D-050): model v1 plus non-starts, retirements and neutralisations.

Pace, tyres, fuel, pit stops and the common plan are exactly model v1's (`build_inputs_v1`, variant v1).
On top, from the earlier non-holdout races' incident facts read through race k's own view
(`estimation.incidents`), and the 2023-2025 circuit history:

- `incident.hazard_per_lap.<team>`: retirement probability per lap after lap 1, with its gamma sd. It is
  drawn per simulation and clipped to [0, 1] (`experiments.assemble`).
- `incident.lap1_hazard`, `incident.dns_prob`: field-wide.
- `incident.p_given_retirement.<KIND>` and `incident.rate_per_race.<KIND>` for SC, VSC and RED, each
  multiplied by the circuit factor.
- `incident.sc_laps`, `incident.vsc_laps`: the durations to draw from.
- `incident.sc_ratio`, `incident.vsc_ratio`: lap-time ratios under each.
- Assumed: `incident.sc_catchup_ratio`, `incident.sc_queue_gap_s`, `incident.restart_gap_s`,
  `incident.pit_bypass_s`.

**Declared variants (D-045, before their results):**
- v2: everything above.
- v2b: retirements and non-starts only, with no neutralisations.
- v2c: every team gets the field hazard.

The strategy is still the fixed v1 plan. A car does not react to a Safety Car; a planned stop that falls
under one is simply cheaper. Reacting is Stage 5c.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from f1sim.config.layers import LayeredParameters, Settings, read_yaml
from f1sim.data.asof import DataView
from f1sim.errors import ConfigError
from f1sim.estimation.history import RaceFacts
from f1sim.estimation.incidents import KINDS, IncidentEstimate, IncidentFacts, circuit_factors, estimate
from f1sim.estimation.prerace import PreRace
from f1sim.estimation.v1 import V1Config, V1Inputs, _p, build_inputs_v1
from f1sim.models.params import Layer, Origin, Param, Status

MODEL_V2_PATH = Path(__file__).resolve().parent.parent / "config" / "model_v2.yaml"

VARIANTS = {
    # name: (team hazards, neutralisations). D-045: declared before their results.
    "v2": (True, True),
    "v2b": (True, False),
    "v2c": (False, True),
}


@dataclass(frozen=True)
class V2Config:
    model_version: str
    assumed: dict
    priors: dict
    default_durations: dict
    source: str

    def a(self, key: str) -> float:
        return float(self.assumed[key]["value"])

    def p(self, key: str) -> tuple[float, float]:
        return float(self.priors[key]["value"]), float(self.priors[key]["weight"])


def load_v2_config(path: Path | None = None) -> V2Config:
    path = Path(path or MODEL_V2_PATH)
    raw = read_yaml(path)
    try:
        durations = {"SC": tuple(int(x) for x in raw["default_durations"]["sc_laps"]),
                     "VSC": tuple(int(x) for x in raw["default_durations"]["vsc_laps"])}
        cfg = V2Config(str(raw["model_version"]), dict(raw["assumed"]), dict(raw["priors"]), durations,
                       f"config:{path.name}")
        for key in ("sc_catchup_ratio", "sc_queue_gap_s", "restart_gap_s", "pit_bypass_s",
                    "team_hazard_weight_laps", "circuit_kappa_races", "min_periods_for_durations"):
            cfg.a(key)
        for key in ("field_hazard_per_lap", "lap1_hazard", "dns_prob", "sc_ratio", "vsc_ratio",
                    *(f"p_{k.lower()}_given_retirement" for k in KINDS), *(f"rate_{k.lower()}_per_race" for k in KINDS)):
            cfg.p(key)
    except (KeyError, TypeError, ValueError) as exc:
        raise ConfigError(f"{path.name}: malformed ({exc})") from None
    return cfg


class IncidentFactsCache:
    """Incident facts computed once per backtest, through the view of the first race that needs them."""

    def __init__(self) -> None:
        self._facts: dict[str, IncidentFacts] = {}

    def get(self, view: DataView, event_id: str) -> IncidentFacts:
        from f1sim.estimation.incidents import incident_facts

        if event_id not in self._facts:
            self._facts[event_id] = incident_facts(view, event_id)
        return self._facts[event_id]


@dataclass(frozen=True)
class V2Inputs(V1Inputs):
    incidents: IncidentEstimate | None = None


def incident_params(est: IncidentEstimate, cfg: V2Config, teams: list[str], snap: str, src: str) -> tuple[list[Param], list[Param]]:
    """(estimated, defaults) incident parameters for the layers."""
    est_status = Status.ESTIMATED if est.races else Status.ASSUMED
    E, D = Layer.ESTIMATED, Layer.DEFAULT
    fac = ", ".join(f"{k} {v:.2f}" for k, v in est.circuit_factor.items())
    circuit = f"circuit factor {fac} from {est.circuit_races} race(s) in 2023-2025"
    estimated: list[Param] = []
    for t in teams:
        h, sd = est.hazard_by_team[t]
        estimated.append(_p(f"incident.hazard_per_lap.{t}", round(h, 6), "probability", est_status, Origin.DERIVED, E,
                            src, f"retirements after lap 1 over car-laps, shrunk toward the field {est.field_hazard:.5f}; "
                            "gamma sd, clipped to [0, 1] when drawn", sd=round(sd, 6), n=est.races, snap=snap))
    estimated.append(_p("incident.lap1_hazard", round(est.lap1_hazard, 5), "probability", est_status, Origin.DERIVED,
                        E, src, "lap-1 retirements over starts, with a beta prior", n=est.races, snap=snap))
    estimated.append(_p("incident.dns_prob", round(est.dns_prob, 5), "probability", est_status, Origin.DERIVED, E,
                        src, "non-starts over entries, with a beta prior", n=est.races, snap=snap))
    for k in KINDS:
        estimated.append(_p(f"incident.p_given_retirement.{k}", round(est.p_given_retirement[k], 5), "probability",
                            est_status, Origin.DERIVED, E, src, f"periods within one lap of a retirement over "
                            f"retirements, with a beta prior; x {circuit}", n=est.races, snap=snap))
        estimated.append(_p(f"incident.rate_per_race.{k}", round(est.independent_rate[k], 5), "1/race", est_status,
                            Origin.DERIVED, E, src, f"other periods per race, with a gamma prior; x {circuit}",
                            n=est.races, snap=snap))
    estimated.append(_p("incident.sc_laps", est.sc_laps, "laps", est_status, Origin.DERIVED, E, src,
                        "Safety Car durations in earlier races, drawn uniformly", snap=snap))
    estimated.append(_p("incident.vsc_laps", est.vsc_laps, "laps", est_status, Origin.DERIVED, E, src,
                        "VSC durations in earlier races, drawn uniformly", snap=snap))
    for k in ("SC", "VSC"):
        estimated.append(_p(f"incident.{k.lower()}_ratio", round(est.ratios[k], 4), "ratio", est_status, Origin.DERIVED,
                            E, src, f"median lap under the {k} over the race's median clean lap, with a weak prior",
                            snap=snap))
    defaults = [
        _p(f"incident.{key}", cfg.a(key), units, Status.ASSUMED, Origin.DEFAULT, D, f"{cfg.source}#{key}",
           cfg.assumed[key]["why"])
        for key, units in (("sc_catchup_ratio", "ratio"), ("sc_queue_gap_s", "s"), ("restart_gap_s", "s"),
                           ("pit_bypass_s", "s"))
    ]
    return estimated, defaults


def build_inputs_v2(view: DataView, pre: PreRace, settings: Settings, history: list[RaceFacts],
                    incident_history: list[IncidentFacts], *, config_v1: V1Config | None = None,
                    config: V2Config | None = None, variant: str = "v2") -> V2Inputs:
    if variant not in VARIANTS:
        raise ConfigError(f"unknown model v2 variant {variant!r} (known: {', '.join(VARIANTS)})")
    team_hazards, neutralisations = VARIANTS[variant]
    cfg = config or load_v2_config()
    base = build_inputs_v1(view, pre, settings, history, config=config_v1, variant="v1")
    teams = sorted(set(pre.team_ids))
    if neutralisations:
        factors, n_circuit = circuit_factors(view, pre.event_id, cfg.a("circuit_kappa_races"))
    else:
        factors, n_circuit = {k: 1.0 for k in KINDS}, 0
    est = estimate(sorted(incident_history, key=lambda f: f.event_id), teams, cfg, factors, n_circuit,
                   team_hazards=team_hazards, neutralisations=neutralisations)
    snap = view.snapshot_id
    src = f"model {variant} from {est.races} earlier race(s), snapshot {snap}"
    if neutralisations:
        src += " and the 2023-2025 OpenF1 race history"
    estimated, defaults = incident_params(est, cfg, teams, snap, src)
    layers = LayeredParameters(base.layers.defaults + tuple(defaults), base.layers.estimated + tuple(estimated))
    hz = sorted(v[0] for v in est.hazard_by_team.values())
    note = (f"{variant}: {est.races} earlier race(s); hazard per lap {hz[0]:.4f}-{hz[-1]:.4f}, lap 1 "
            f"{est.lap1_hazard:.3f}, DNS {est.dns_prob:.3f}; per retirement SC/VSC/red "
            + "/".join(f"{est.p_given_retirement[k]:.2f}" for k in KINDS) + "; other periods per race "
            + "/".join(f"{est.independent_rate[k]:.2f}" for k in KINDS))
    return V2Inputs(base.template, layers, base.regulations, base.notes + (note,), base.prediction, est)
