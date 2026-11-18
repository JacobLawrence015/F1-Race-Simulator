"""Model v6 (DECISIONS.md D-055): model v5b, the current model, plus weather from the notices before the start.

Everything of model v5b is kept. On top (`estimation.weather`, MATHS.md 13):
- **The start.** If the last grip notice before the start declared Low Grip Conditions, the race starts on a
  wet track, its wetness drawn per simulation from `start_wetness_low_grip`. Otherwise it starts dry.
- **Rain in the race,** from the FIA's pre-start rain risk R. The per-lap rain probability gives
  P(rain at some point) = min(0.99, s x R), with s fitted walk-forward to how often the earlier races had
  tyre-changing rain.
- **Tyres.** The template gains the INTERMEDIATE and WET compounds. The weather engine
  (`models.race.WeatherConfig`) switches each car at the crossover by its own margin. The penalties and
  wetness dynamics are assumed (`config/model_v6.yaml`).
- **Retirements** are more likely on a wet track (`hazard_factor`).

With no rain risk and no Low Grip notice, the race is run exactly as model v5b runs it.

**Declared variants (D-045, before their results):**
- v6: all of the above.
- v6b: v6 without rain in the race (only the start condition).
- v6c: v6 with the rain risk taken at face value (s = 1, not fitted).
"""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from pathlib import Path

from f1sim.config.layers import LayeredParameters, Settings, read_yaml
from f1sim.data.asof import DataView
from f1sim.errors import ConfigError
from f1sim.estimation.history import RaceFacts
from f1sim.estimation.incidents import IncidentFacts
from f1sim.estimation.prerace import PreRace
from f1sim.estimation.tyre_choice import PlanChoices
from f1sim.estimation.v1 import V1Config, _p
from f1sim.estimation.v2 import V2Config
from f1sim.estimation.v4 import V4Config
from f1sim.estimation.v5 import V5Config, V5Inputs, build_inputs_v5
from f1sim.estimation.weather import ChainSettings, WeatherFacts, fit_rain_scale, lap_rain_prob, prestart_weather
from f1sim.models.params import Layer, Origin, Param, Status

MODEL_V6_PATH = Path(__file__).resolve().parent.parent / "config" / "model_v6.yaml"
FAMILIES = ("SLICK", "INTERMEDIATE", "WET")
WET_COMPOUNDS = ("INTERMEDIATE", "WET")

VARIANTS = {
    # name: (rain in the race, fitted scale). D-045: declared before their results. The start is in all three.
    "v6": (True, True),
    "v6b": (False, True),
    "v6c": (True, False),
}


@dataclass(frozen=True)
class V6Config:
    model_version: str
    assumed: dict
    source: str

    def a(self, key: str):
        return self.assumed[key]["value"]

    @property
    def chain(self) -> ChainSettings:
        return ChainSettings(float(self.a("persistence")), tuple(float(x) for x in self.a("wet_rates")),
                             float(self.a("dry_rate")), float(self.a("lgc_wetness")), int(self.a("rain_draws")))


def load_v6_config(path: Path | None = None) -> V6Config:
    path = Path(path or MODEL_V6_PATH)
    raw = read_yaml(path)
    try:
        cfg = V6Config(str(raw["model_version"]), dict(raw["assumed"]), f"config:{path.name}")
        for key in ("start_wetness_low_grip", "wet_deg_frac", "switch_margin_s", "switch_margin_sd_s", "hazard_factor",
                    "rain_scale_prior_log_sd"):
            cfg.a(key)
        for key in ("penalty_base_frac", "penalty_slope_frac"):
            for f in FAMILIES:
                float(cfg.a(key)[f])
        cfg.chain
    except (KeyError, TypeError, ValueError) as exc:
        raise ConfigError(f"{path.name}: malformed ({exc})") from None
    return cfg


@dataclass(frozen=True)
class V6Inputs(V5Inputs):
    rain_risk: float | None = None
    low_grip_start: bool = False
    rain_scale: float = 1.0
    lap_rain_prob: float = 0.0


def build_inputs_v6(view: DataView, pre: PreRace, settings: Settings, history: list[RaceFacts],
                    incident_history: list[IncidentFacts], choice_history: list[PlanChoices],
                    weather_history: list[WeatherFacts], *, config_v1: V1Config | None = None,
                    config_v2: V2Config | None = None, config_v5: V5Config | None = None,
                    config_v4: V4Config | None = None, config: V6Config | None = None,
                    variant: str = "v6") -> V6Inputs:
    if variant not in VARIANTS:
        raise ConfigError(f"unknown model v6 variant {variant!r} (known: {', '.join(VARIANTS)})")
    in_race, fitted = VARIANTS[variant]
    cfg = config or load_v6_config()
    base = build_inputs_v5(view, pre, settings, history, incident_history, choice_history, config_v1=config_v1,
                           config_v2=config_v2, config=config_v5, config_v4=config_v4, variant="v5b")
    snap = view.snapshot_id
    ps = prestart_weather(view, pre.event_id)
    scale, races, wet_races, risk_sum = 1.0, 0, 0, 0.0
    if fitted and in_race:
        scale, races, wet_races, risk_sum = fit_rain_scale(weather_history, cfg.chain,
                                                           float(cfg.a("rain_scale_prior_log_sd")))
    risk = ps.rain_risk if (in_race and ps.rain_risk is not None) else 0.0
    p = lap_rain_prob(risk * scale, pre.n_laps, cfg.chain.persistence) if risk > 0 else 0.0
    start = tuple(float(x) for x in cfg.a("start_wetness_low_grip")) if ps.low_grip else (0.0,)
    mu = base.prediction.ref_lap0_s

    src_pre = f"snapshot:{snap}#race_control/{pre.event_id}:R (notices before the start, P-007)"
    D, E = Layer.DEFAULT, Layer.ESTIMATED
    A = Status.ASSUMED

    def assumed(name, value, units, key, why=None):
        return _p(name, value, units, A, Origin.DEFAULT, D, f"{cfg.source}#{key}", why or cfg.assumed[key]["why"])

    new: list[Param] = [
        _p("weather.rain_prob", round(p, 6), "probability", Status.ESTIMATED if risk else A, Origin.DERIVED, E, src_pre,
           (f"FIA rain risk {risk:.0%} x scale {scale:.3f} = P(rain at some point) {min(0.99, risk * scale):.3f}, "
            f"spread over {pre.n_laps} laps with persistence {cfg.chain.persistence}") if risk else
           ("no rain in the race in this variant" if not in_race else "no rain-risk notice, or a risk of 0%"), snap=snap),
        _p("weather.start_wetness", start, "wetness", A, Origin.DERIVED, E, src_pre,
           "Low Grip Conditions declared before the start" if ps.low_grip else "no Low Grip notice before the start: dry",
           snap=snap),
        assumed("weather.persistence", cfg.chain.persistence, "correlation", "persistence"),
        assumed("weather.wet_rates", cfg.chain.wet_rates, "wetness", "wet_rates"),
        assumed("weather.dry_rate", cfg.chain.dry_rate, "wetness", "dry_rate"),
        assumed("weather.switch_margin_s", float(cfg.a("switch_margin_s")), "s", "switch_margin_s"),
        assumed("weather.switch_margin_sd_s", float(cfg.a("switch_margin_sd_s")), "s", "switch_margin_sd_s"),
        assumed("weather.lgc_wetness", cfg.chain.lgc_wetness, "wetness", "lgc_wetness"),
        assumed("weather.hazard_factor", float(cfg.a("hazard_factor")), "ratio", "hazard_factor"),
    ]
    for f in FAMILIES:
        new.append(assumed(f"weather.penalty_base_s.{f}", round(float(cfg.a("penalty_base_frac")[f]) * mu, 4), "s",
                           "penalty_base_frac", f"{cfg.a('penalty_base_frac')[f]} x the typical lap {mu:.3f} s"))
        new.append(assumed(f"weather.penalty_slope_s.{f}", round(float(cfg.a("penalty_slope_frac")[f]) * mu, 4), "s",
                           "penalty_slope_frac", f"{cfg.a('penalty_slope_frac')[f]} x the typical lap {mu:.3f} s"))
    wet_deg = round(float(cfg.a("wet_deg_frac")) * mu, 6)
    for c in WET_COMPOUNDS:
        new += [assumed(f"tyre.{c}.offset_s", 0.0, "s", "penalty_base_frac", "the family penalty carries the pace"),
                assumed(f"tyre.{c}.deg_form", "linear", "form", "wet_deg_frac"),
                assumed(f"tyre.{c}.deg_coefs", (wet_deg,), "s", "wet_deg_frac")]
    names = {q.name for q in new}
    layers = LayeredParameters(
        tuple(q for q in base.layers.defaults if q.name not in names) + tuple(q for q in new if q.layer == D),
        tuple(q for q in base.layers.estimated if q.name not in names) + tuple(q for q in new if q.layer == E),
        base.layers.overrides,
    )
    t = base.template
    template = dataclasses.replace(t, compounds=tuple(t.compounds) + WET_COMPOUNDS,
                                   compound_is_dry=tuple(t.compound_is_dry) + (False, False))
    notes = list(base.notes)
    notes.append(f"{variant}: rain risk {'none' if ps.rain_risk is None else f'{ps.rain_risk:.0%}'}"
                 + (f", scale {scale:.3f} from {races} earlier race(s) ({wet_races} with tyre-changing rain, risks "
                    f"summing to {risk_sum:.2f})" if fitted and in_race else "")
                 + f"; per-lap rain {p:.4f}; start {'wet (Low Grip notice)' if ps.low_grip else 'dry'}")
    return V6Inputs(template, layers, base.regulations, tuple(notes), base.prediction, base.incidents, base.fit,
                    base.lane_loss_s, base.green_stop_loss_s, base.menu_plans, base.menu_mass, ps.rain_risk,
                    ps.low_grip, scale, p)
